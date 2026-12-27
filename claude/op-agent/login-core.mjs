// op-login の本体。CLI（op-login.mjs）と MCP（op-login-mcp.mjs）から使う。
// - 会社ごとの常駐 Chrome（profiles.mjs）の今のページに、その会社の金庫のログインを入れる。
// - 値（ID・パスワード・ワンタイムコード）は返さない。Claude の会話に入らない。
// - ページの登録ドメインと項目の URL が一致するときだけ入れる（item を指定しても同じ）。偽サイト対策。
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";
import { ACCOUNT, profileOf } from "./profiles.mjs";

const CACHE_TTL_MS = 10 * 60 * 1000;

class LoginError extends Error {
  constructor(message, extra = {}) { super(message); this.extra = extra; }
}

function token(service) {
  try {
    return execFileSync("security", ["find-generic-password", "-a", process.env.USER, "-s", service, "-w"],
      { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  } catch {
    throw new LoginError(`この会社のサービスアカウントのトークンがキーチェーンにありません（${service}）`);
  }
}

function opWith(service) {
  const env = { ...process.env, OP_SERVICE_ACCOUNT_TOKEN: token(service) };
  delete env.OP_ACCOUNT;
  return (argv) => execFileSync("op", argv, { encoding: "utf8", env, stdio: ["ignore", "pipe", "pipe"] });
}

// --- 読み取り先（2026-12-27） ----------------------------------------------
// Mac mini の 1Password Connect（dotfiles/remote/op-connect）が生きていればそちらを使う。キャッシュするので回数の上限が無い。
// 落ちているとき・トークンが無いときは、今までどおりサービスアカウントの op（全社で 1 日 1,000 回まで）。
// トークンは fetch のヘッダで渡す（コマンド引数に出さない）。
async function connectBackend(company) {
  if (process.env.OP_AGENT_NO_CONNECT) return null;
  let host, tok;
  try { host = readFileSync(join(homedir(), ".config", "kaino", "op-connect-host"), "utf8").trim(); } catch { return null; }
  try {
    tok = execFileSync("security", ["find-generic-password", "-a", process.env.USER, "-s", `op-connect-claude-${company}`, "-w"],
      { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  } catch { return null; }
  if (!host || !tok) return null;
  try {
    const r = await fetch(`${host}/heartbeat`, { signal: AbortSignal.timeout(2000) });
    if (!r.ok) return null;
  } catch { return null; }
  const get = async (path) => {
    const r = await fetch(host + path, { headers: { Authorization: `Bearer ${tok}` }, signal: AbortSignal.timeout(15000) });
    if (!r.ok) throw new LoginError(`Connect が ${r.status} を返しました（${path.split("?")[0]}）`);
    return r.json();
  };
  let vaultIds;
  const vid = async (name) => {
    vaultIds ??= Object.fromEntries((await get("/v1/vaults")).map((v) => [v.name, v.id]));
    return vaultIds[name];
  };
  return {
    kind: "connect",
    async list(vault) {
      const id = await vid(vault);
      if (!id) return null;
      // Connect の filter は title にしか効かないので、手元で LOGIN に絞る
      return (await get(`/v1/vaults/${id}/items`)).filter((i) => i.category === "LOGIN")
        .map((i) => ({ id: i.id, title: i.title, info: i.additionalInformation, urls: i.urls }));
    },
    async full(item) { return get(`/v1/vaults/${await vid(item.vault)}/items/${item.id}`); },
    async otp(item) {
      const f = ((await this.full(item)).fields || []).find((x) => x.type === "OTP" && x.totp);
      if (!f) throw new LoginError("この項目にワンタイムパスワードがありません", { item: item.title });
      return String(f.totp);
    },
  };
}

function cliBackend(service) {
  const op = opWith(service);
  return {
    kind: "service-account",
    async list(vault) {
      return JSON.parse(op(["item", "list", "--vault", vault, "--categories", "Login", "--format", "json"]))
        .map((i) => ({ id: i.id, title: i.title, info: i.additional_information, urls: i.urls }));
    },
    async full(item) { return JSON.parse(op(["item", "get", item.id, "--vault", item.vault, "--reveal", "--format", "json"])); },
    async otp(item) { return op(["item", "get", item.id, "--vault", item.vault, "--otp"]).trim(); },
  };
}

// --- ドメインの比較 -------------------------------------------------------
const norm = (h) => h.toLowerCase().replace(/^www\./, "");
export function hostOf(u) {
  try { return norm(new URL(/^[a-z]+:\/\//i.test(u) ? u : `https://${u}`).hostname); } catch { return null; }
}
// 登録ドメイン（eTLD+1）で比べる。login.ngrok.com と dashboard.ngrok.com は同じサイト。
const SLD = new Set(["co", "ne", "or", "ac", "go", "ed", "lg", "gr", "ad", "com", "net", "org", "gov", "edu"]);
export function site(h) {
  if (!h) return null;
  if (/^[\d.]+$/.test(h) || !h.includes(".")) return h;
  const p = h.split(".");
  const n = p.length >= 3 && p[p.length - 1].length === 2 && SLD.has(p[p.length - 2]) ? 3 : 2;
  return p.slice(-n).join(".");
}
const sameSite = (a, b) => a && b && site(a) === site(b);

// 候補を見分けるための ID のヒント（一部を伏せる）。例: yo***@pref.co.jp
function mask(s) {
  if (!s) return undefined;
  const [u, d] = String(s).split("@");
  const head = u.slice(0, 2) + "***";
  return d ? `${head}@${d}` : head;
}

// --- 項目一覧（ID・名前・URL だけを10分キャッシュ） ------------------------
async function index(prof, be, force = false) {
  const dir = join(homedir(), ".cache", "op-agent");
  const file = join(dir, `index-${prof.company}.json`);
  try {
    // Connect なら回数の上限が無いので一覧は 24 時間使い回す（合う項目が無ければ呼び出し側が取り直す）
    const ttl = be.kind === "connect" ? 24 * 60 * 60 * 1000 : CACHE_TTL_MS;
    if (!force && Date.now() - statSync(file).mtimeMs < ttl) return JSON.parse(readFileSync(file, "utf8"));
  } catch {}
  const items = [];
  for (const vault of prof.vaults) {
    let list;
    try {
      list = await be.list(vault);
    } catch {
      continue; // まだ権限が無い金庫は飛ばす
    }
    for (const i of list || []) {
      items.push({ id: i.id, vault, title: i.title, account: mask(i.info), urls: (i.urls || []).map((u) => u.href).filter(Boolean) });
    }
  }
  mkdirSync(dir, { recursive: true, mode: 0o700 });
  writeFileSync(file, JSON.stringify(items), { mode: 0o600 });
  return items;
}

// --- ページと入力欄 -------------------------------------------------------
async function pickPage(browser, urlContains) {
  const pages = browser.contexts().flatMap((c) => c.pages()).filter((p) => /^https?:/.test(p.url()));
  if (!pages.length) throw new LoginError("http(s) のページが開いていません");
  if (urlContains) {
    const p = pages.find((p) => p.url().includes(urlContains));
    if (!p) throw new LoginError(`URL に「${urlContains}」を含むページがありません`, { pages: pages.map((p) => p.url()) });
    return p;
  }
  for (const p of [...pages].reverse()) {
    try { if (await p.evaluate(() => document.visibilityState === "visible")) return p; } catch {}
  }
  return pages[pages.length - 1];
}

async function firstVisible(page, selectors) {
  for (const frame of page.frames()) {
    for (const sel of selectors) {
      const loc = frame.locator(sel);
      const n = await loc.count().catch(() => 0);
      for (let i = 0; i < n; i++) {
        const el = loc.nth(i);
        if (await el.isVisible().catch(() => false) && await el.isEditable().catch(() => false)) return el;
      }
    }
  }
  return null;
}

const USER_SEL = [
  'input[autocomplete="username"]', 'input[autocomplete="email"]', 'input[type="email"]',
  'input[name*="user" i]', 'input[id*="user" i]', 'input[name*="mail" i]', 'input[id*="mail" i]',
  'input[name*="login" i]', 'input[id*="login" i]', 'input[name*="account" i]', 'input[type="tel"]',
  'input[type="text"]',
];
const PASS_SEL = ['input[type="password"]'];
const OTP_SEL = [
  'input[autocomplete="one-time-code"]', 'input[name*="otp" i]', 'input[id*="otp" i]',
  'input[name*="totp" i]', 'input[name*="code" i]', 'input[id*="code" i]', 'input[name*="mfa" i]',
  'input[name*="2fa" i]', 'input[inputmode="numeric"]', 'input[type="number"]', 'input[type="text"]',
];

// --- 本体 -----------------------------------------------------------------
// opts: { item, otp, submit, list, urlContains, cwd }
export async function login(opts = {}) {
  const state = {};
  try {
    return await loginInner(opts, state);
  } finally {
    // connectOverCDP の close() は接続を切るだけで Chrome は閉じない（Playwright の仕様）。MCP で接続が溜まらないように必ず切る
    await state.browser?.close().catch(() => {});
  }
}

async function loginInner(opts, state) {
  const prof = profileOf(opts.cwd || process.cwd());
  if (!prof.vaults.length) throw new LoginError(`${prof.company} には自動ログイン用の金庫を設定していません`);
  const be = (await connectBackend(prof.company)) || cliBackend(prof.keychainService);
  let browser;
  try {
    browser = state.browser = await chromium.connectOverCDP(prof.cdp);
  } catch {
    throw new LoginError(`${prof.company} の Chrome（${prof.cdp}）につながりません。先に Playwright MCP でページを開いてください`);
  }
  const page = await pickPage(browser, opts.urlContains);
  const host = hostOf(page.url());
  let all = await index(prof, be);
  if (!all.some((i) => i.urls.some((u) => sameSite(hostOf(u), host)))) all = await index(prof, be, true);
  let cands = all.filter((i) => i.urls.some((u) => sameSite(hostOf(u), host)));
  if (opts.item) cands = cands.filter((i) => i.id === opts.item || i.title === opts.item || i.title.includes(opts.item));
  const brief = cands.map((c) => ({ id: c.id, title: c.title, account: c.account }));
  if (opts.list) return { company: prof.company, via: be.kind, page: host, candidates: brief };
  if (!cands.length) throw new LoginError(`このページ（${host}）に合うログインが ${prof.company} の金庫にありません`, { company: prof.company });
  if (cands.length > 1) throw new LoginError("候補が複数あります。item に id を指定してください", { page: host, candidates: brief });

  const item = cands[0];
  const filled = [];
  let submitEl;
  if (opts.otp) {
    const code = await be.otp(item);
    const el = await firstVisible(page, OTP_SEL);
    if (!el) throw new LoginError("ワンタイムコードの入力欄が見つかりません", { item: item.title });
    await el.fill(code);
    filled.push("otp");
    submitEl = el;
  } else {
    const full = await be.full(item);
    const val = (p) => (full.fields || []).find((f) => f.purpose === p)?.value;
    const pass = await firstVisible(page, PASS_SEL);
    const user = await firstVisible(page, USER_SEL);
    if (user && val("USERNAME")) { await user.fill(val("USERNAME")); filled.push("username"); }
    if (pass && val("PASSWORD")) { await pass.fill(val("PASSWORD")); filled.push("password"); }
    if (!filled.length) throw new LoginError("ID・パスワードの入力欄が見つかりません", { item: item.title, page: host });
    submitEl = pass || user;
  }
  if (opts.submit) await submitEl.press("Enter");
  return {
    ok: true, company: prof.company, via: be.kind, item: item.title, page: host, filled, submitted: !!opts.submit,
    note: filled.includes("password") || opts.otp ? undefined : "パスワード欄がまだ出ていません。次へ進んでからもう一度実行してください",
  };
}

export { LoginError, connectBackend, index as _index }; // _index は試験用
