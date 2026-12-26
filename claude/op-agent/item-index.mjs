// op-login の項目一覧（ID・名前・URL・伏せた ID・金庫の名前と ID だけ。パスワードなどの値は保存しない）と、op の呼び出し。
// 読み取りの上限はアカウント全体で1日1,000回なので、一覧は長く使い回す（README「読み取りの上限」）。
import { execFileSync } from "node:child_process";
import { chmodSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

export const TTL_MS = 24 * 60 * 60 * 1000; // 一覧を使い回す時間
export const MIN_INTERVAL_MS = 10 * 60 * 1000; // 取り直しの間隔の下限（失敗した回も数える。同じ会社の全セッションで共通）

export class LoginError extends Error {
  constructor(message, extra = {}) { super(message); this.extra = extra; }
}
export class LimitError extends LoginError {
  constructor() {
    super("1Password の読み取り上限に達しています（アカウント全体で1日1,000回、またはトークンごとに1時間1,000回）。" +
      "項目が無いわけではありません。くり返さず、時間を空けてください。リセットの目安は op service-account ratelimit で見られます", { limited: true });
  }
}

// op を1回動かす。bin は op-shim.sh（呼び出しの記録を残すため。トークンを渡すと本物の op をそのまま動かす）
export function runner(bin, token) {
  const env = { ...process.env, OP_SERVICE_ACCOUNT_TOKEN: token, OP_AGENT_CALLER: "op-login" };
  delete env.OP_ACCOUNT;
  return (argv) => {
    try {
      return execFileSync(bin, argv, { encoding: "utf8", env, stdio: ["ignore", "pipe", "pipe"] });
    } catch (e) {
      const err = String(e.stderr || "");
      if (/too many requests|rate-limited/i.test(err)) throw new LimitError();
      throw new LoginError(`op ${argv.slice(0, 2).join(" ")} が失敗しました: ${err.trim().split("\n")[0].slice(0, 300) || e.code || `終了コード ${e.status}`}`);
    }
  };
}

// 候補を見分けるための ID のヒント（一部を伏せる）。例: yo***@pref.co.jp
function mask(s) {
  if (!s) return undefined;
  const [u, d] = String(s).split("@");
  const head = u.slice(0, 2) + "***";
  return d ? `${head}@${d}` : head;
}

// 保存する形: { v: 2, vaultIds: {金庫名: ID}, vaultListAt, vaults: {金庫ID: { at, items }} }
// 金庫ごとに取った時刻を持ち、要る金庫だけ取り直す。項目に持つのは PR #19 と同じ
// （ID・名前・URL・伏せた ID・金庫の名前と ID）。値・ID の全文・トークンは保存しない。
function emptyState() { return { v: 2, vaultIds: {}, vaultListAt: 0, vaults: {} }; }

// PR #19 の形（{ at, partial, items }）で残っていたら、金庫ごとに分けて引き継ぐ
function upgrade(saved) {
  if (!saved) return emptyState();
  if (saved.v === 2) return saved;
  const st = emptyState();
  for (const i of saved.items || []) {
    if (!i.vaultId) continue;
    st.vaultIds[i.vault] = i.vaultId;
    (st.vaults[i.vaultId] ||= { at: saved.partial ? 0 : saved.at, items: [] }).items.push(i);
  }
  return st;
}

function listVault(op, vault, vaultId) {
  const list = JSON.parse(op(["item", "list", "--vault", vaultId, "--categories", "Login", "--format", "json"]));
  return list.map((i) => ({ id: i.id, vault, vaultId, title: i.title, account: mask(i.additional_information), urls: (i.urls || []).map((u) => u.href).filter(Boolean) }));
}

// match(items) が候補を返す。
// - 合う項目があり、その項目の金庫が1日以内に取ったものなら、op を呼ばない
// - 合う項目の金庫が古いときは、その金庫だけ取り直す
// - 合う項目が無いときは、まだ取っていない金庫 → 取ってから長い金庫の順に1つずつ取り直し、見つかったところで止める
// - refresh のときは全部の金庫を取り直す
// 取り直しは会社ごとに10分に1回まで（失敗した回も数える。同じ会社の全セッションで共通）。
// 取れなかった金庫は、前に取った一覧をそのまま残す。
export function findItems(prof, op, match, { refresh = false, dir = join(homedir(), ".cache", "op-agent"), now = Date.now } = {}) {
  // 旧版（index-<会社>.json・10分）を使う起動中の MCP と形が違うので、別の名前にする
  const file = join(dir, `items-${prof.company}.json`);
  const stateFile = join(dir, `items-${prof.company}.state.json`);
  const read = (f) => { try { return JSON.parse(readFileSync(f, "utf8")); } catch { return null; } };
  const write = (f, o) => {
    mkdirSync(dir, { recursive: true, mode: 0o700 });
    const tmp = `${f}.${process.pid}`;
    writeFileSync(tmp, JSON.stringify(o), { mode: 0o600 });
    chmodSync(tmp, 0o600);
    renameSync(tmp, f);
  };

  const saved = read(file);
  const st = upgrade(saved);
  const all = () => prof.vaults.flatMap((name) => st.vaults[st.vaultIds[name]]?.items || []);
  const fresh = (vaultId) => st.vaults[vaultId] && now() - st.vaults[vaultId].at < TTL_MS;
  let found = match(all());
  const foundVaults = [...new Set(found.map((i) => i.vaultId))];
  if (found.length && !refresh && foundVaults.every(fresh)) return found;

  // まだ一度も取っていない金庫（ID が分かっていて一覧が無いもの）。これは1つにつき1回しか取らないので、10分の下限の外で取る
  const unfetched = prof.vaults.filter((n) => st.vaultIds[n] && !st.vaults[st.vaultIds[n]]);
  const last = read(stateFile);
  const gated = last && now() - last.at < MIN_INTERVAL_MS;
  if (gated && (found.length || last.limited || !unfetched.length)) {
    if (found.length) return found;
    if (last.limited) throw new LimitError();
    if (saved || last.ok) return [];
    throw new LoginError("1Password の項目一覧を直前に取れなかったので、まだ取り直しません（間隔の下限は10分）");
  }
  if (!gated) write(stateFile, { at: now() }); // 先に書く。ほかのセッションが同時に取り直さないように

  // 取り直す金庫の順番（見つかったら止める）
  // - 合う項目がある: その項目の金庫だけ
  // - 下限の10分以内: まだ取っていない金庫だけ
  // - 合う項目が無い: まだ取っていない金庫（会社の並び順）→ 取ってから長い金庫の順
  const age = (n) => st.vaults[st.vaultIds[n]]?.at ?? -Infinity;
  const plan = found.length && !refresh ? prof.vaults.filter((n) => foundVaults.includes(st.vaultIds[n]))
    : gated ? unfetched
    : refresh ? prof.vaults
    : [...prof.vaults].sort((a, b) => age(a) - age(b)); // 並び順は保たれる（同じ値どうしは元の順）
  const stopEarly = !refresh;
  let failed = 0, changed = false, limited = null;
  const ensureIds = () => {
    // 金庫の ID は一度引けば使い回す。引き直すのは、まだ引いていないとき・金庫の一覧取りに失敗したあと（vaultListAt=0）・
    // ID の無い名前（権限が無い金庫）があって前に引いてから1日たったときだけ
    if (st.vaultListAt && (plan.every((n) => st.vaultIds[n]) || now() - st.vaultListAt < TTL_MS)) return;
    // 会社の金庫の分だけ残す（サービスアカウントが読めるほかの金庫の名前は保存しない）
    st.vaultIds = Object.fromEntries(JSON.parse(op(["vault", "list", "--format", "json"])).filter((v) => prof.vaults.includes(v.name)).map((v) => [v.name, v.id]));
    st.vaultListAt = now();
    changed = true;
  };
  try {
    ensureIds();
    for (const name of plan) {
      const vaultId = st.vaultIds[name];
      if (!vaultId) continue; // サービスアカウントにまだ権限が無い金庫は飛ばす
      let items;
      try {
        items = listVault(op, name, vaultId);
      } catch (e) {
        if (e instanceof LimitError) throw e;
        failed++;
        st.vaultListAt = 0; // 金庫を作り直した場合に備え、次の取り直しで ID を引き直す
        changed = true;
        continue; // 前の一覧は残す
      }
      const prev = st.vaults[vaultId];
      if (!items.length && prev?.items.length) { failed++; continue; } // 項目があった金庫が急に0件なら、前の一覧を残す（次の回にまた取る）
      st.vaults[vaultId] = { at: now(), items };
      changed = true;
      if (stopEarly && match(all()).length) break;
    }
  } catch (e) {
    if (!(e instanceof LimitError)) throw e;
    limited = e;
  }

  const items = all();
  if (changed && items.length) write(file, st); // 1件も無い一覧は保存しない（前の一覧も消さない）
  if (limited) write(stateFile, { at: now(), limited: true });
  else if (!gated) write(stateFile, { at: now(), ok: !failed });
  found = match(items);
  if (found.length) return found;
  if (limited) throw limited;
  if (failed && !items.length) throw new LoginError("1Password の項目一覧を取れませんでした");
  return [];
}
