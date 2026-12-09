#!/usr/bin/env node
// op-login: Playwright MCP が操作している Chrome の今のページに、1Password「Claude Agent」金庫のログインを入れる。
// - 値（ID・パスワード・ワンタイムコード）は標準出力に出さない。Claude の会話に入らない。
// - ページのドメインと項目の URL が一致するときだけ入れる（--item で指定しても同じ）。偽サイト対策。
// - 送信はしない（--submit を付けたときだけ Enter）。
//
// 使い方:
//   op-login                 今のページのドメインに合う項目で ID/パスワードを入れる
//   op-login --item <名前|ID> 候補が複数あるとき
//   op-login --otp           ワンタイムコード（TOTP）を入れる
//   op-login --list          今のページに合う候補の名前だけを出す
//   op-login --url <一部>    対象ページを URL の一部で選ぶ（既定は前面のタブ）
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";

const CDP = process.env.OP_AGENT_CDP || "http://127.0.0.1:9333";
const VAULT = "Claude Agent";
const CACHE = join(homedir(), ".cache", "op-agent", "index.json");
const CACHE_TTL_MS = 10 * 60 * 1000;

const args = process.argv.slice(2);
const flag = (n) => args.includes(n);
const opt = (n) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : undefined; };
const out = (o, code = 0) => { console.log(JSON.stringify(o, null, 1)); process.exit(code); };

function token() {
  return execFileSync("security", ["find-generic-password", "-a", process.env.USER, "-s", "op-sa-claude-playwright", "-w"], { encoding: "utf8" }).trim();
}
function op(argv) {
  return execFileSync("op", argv, { encoding: "utf8", env: { ...process.env, OP_SERVICE_ACCOUNT_TOKEN: token() }, stdio: ["ignore", "pipe", "pipe"] });
}

function index(force = false) {
  try {
    if (!force && Date.now() - statSync(CACHE).mtimeMs < CACHE_TTL_MS) return JSON.parse(readFileSync(CACHE, "utf8"));
  } catch {}
  const items = JSON.parse(op(["item", "list", "--vault", VAULT, "--categories", "Login", "--format", "json"]))
    .map((i) => ({ id: i.id, title: i.title, urls: (i.urls || []).map((u) => u.href).filter(Boolean) }));
  mkdirSync(join(homedir(), ".cache", "op-agent"), { recursive: true, mode: 0o700 });
  writeFileSync(CACHE, JSON.stringify(items), { mode: 0o600 });
  return items;
}

// ホスト名の一致: 同じか、どちらかがもう一方のサブドメイン（www. は無視）。
const norm = (h) => h.toLowerCase().replace(/^www\./, "");
function hostOf(u) {
  try { return norm(new URL(/^[a-z]+:\/\//i.test(u) ? u : `https://${u}`).hostname); } catch { return null; }
}
// 登録ドメイン（eTLD+1）で比べる。login.ngrok.com と dashboard.ngrok.com は同じサイト。
const SLD = new Set(["co", "ne", "or", "ac", "go", "ed", "lg", "gr", "ad", "com", "net", "org", "gov", "edu"]);
function site(h) {
  if (!h) return null;
  if (/^[\d.]+$/.test(h) || !h.includes(".")) return h;
  const p = h.split(".");
  const n = p.length >= 3 && p[p.length - 1].length === 2 && SLD.has(p[p.length - 2]) ? 3 : 2;
  return p.slice(-n).join(".");
}
const sameSite = (a, b) => a && b && site(a) === site(b);

async function pickPage(browser) {
  const pages = browser.contexts().flatMap((c) => c.pages()).filter((p) => /^https?:/.test(p.url()));
  if (!pages.length) out({ error: "http(s) のページが開いていません" }, 2);
  const want = opt("--url");
  if (want) {
    const p = pages.find((p) => p.url().includes(want));
    if (!p) out({ error: `URL に「${want}」を含むページがありません`, pages: pages.map((p) => p.url()) }, 2);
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

const browser = await chromium.connectOverCDP(CDP).catch(() =>
  out({ error: `Chrome（${CDP}）につながりません。Playwright MCP を一度使って Chrome を起動してください` }, 2));
const page = await pickPage(browser);
const host = hostOf(page.url());
let all = index();
// 見つからないときはキャッシュが古い可能性があるので、一度だけ読み直す
if (!all.some((i) => i.urls.some((u) => sameSite(hostOf(u), host)))) all = index(true);
if (!all.some((i) => i.urls.some((u) => sameSite(hostOf(u), host)))) { try { statSync(CACHE) && writeFileSync(CACHE, "[]", { mode: 0o600 }); } catch {} ; all = (() => { try { require; } catch {} return null; })() || all; }
let cands = all.filter((i) => i.urls.some((u) => sameSite(hostOf(u), host)));
const pick = opt("--item");
if (pick) cands = cands.filter((i) => i.id === pick || i.title === pick || i.title.includes(pick));

if (flag("--list") || cands.length !== 1) {
  const res = { page: host, candidates: cands.map((c) => ({ id: c.id, title: c.title })) };
  if (!cands.length) res.error = "このページのドメインに合う項目が「Claude Agent」金庫にありません";
  else if (cands.length > 1 && !flag("--list")) res.error = "候補が複数あります。--item <id> で選んでください";
  out(res, flag("--list") && cands.length ? 0 : 2);
}

const item = cands[0];
const filled = [];
if (flag("--otp")) {
  const code = op(["item", "get", item.id, "--vault", VAULT, "--otp"]).trim();
  const el = await firstVisible(page, OTP_SEL);
  if (!el) out({ error: "ワンタイムコードの入力欄が見つかりません", item: item.title }, 2);
  await el.fill(code);
  filled.push("otp");
  if (flag("--submit")) await el.press("Enter");
} else {
  const full = JSON.parse(op(["item", "get", item.id, "--vault", VAULT, "--reveal", "--format", "json"]));
  const val = (p) => (full.fields || []).find((f) => f.purpose === p)?.value;
  const pass = await firstVisible(page, PASS_SEL);
  const user = await firstVisible(page, USER_SEL);
  if (user && val("USERNAME")) { await user.fill(val("USERNAME")); filled.push("username"); }
  if (pass && val("PASSWORD")) { await pass.fill(val("PASSWORD")); filled.push("password"); }
  if (!filled.length) out({ error: "ID・パスワードの入力欄が見つかりません", item: item.title, page: host }, 2);
  if (flag("--submit")) await (pass || user).press("Enter");
}
// browser.close() は呼ばない（CDP 接続先の Chrome を閉じてしまうため）。プロセス終了で接続だけ切れる。
out({ ok: true, item: item.title, page: host, filled, note: filled.includes("password") || flag("--otp") ? undefined : "パスワード欄がまだ出ていません。次へ進んでからもう一度 op-login を実行してください" });
