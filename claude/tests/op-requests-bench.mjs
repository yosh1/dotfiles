// op-login が1日に使う 1Password の読み取り回数を、偽の op で数えて比べる（本物の op・1Password にはつながない）。
// 実行（dotfiles 直下で）: node claude/tests/op-requests-bench.mjs [比べる ref...]
//   既定は origin/master（直す前）・origin/op-read-limit（PR #19）・作業中のファイル（この PR）。
// 回数の数え方は公式の表（https://www.1password.dev/service-accounts/use-with-1password-cli#commands-that-make-multiple-requests）:
//   item list --vault 名前=3・ID=2／item get は金庫と項目が両方 ID なら1、名前があれば3／vault list=1（表に無いので1と仮定）
// 1日の呼び出し方は仮の想定（12/26 の op-login 約31回・時間帯 06,07,08,10,11,16 UTC の推定をなぞったもの。実測ではない）。
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { PROFILES } from "../op-agent/profiles.mjs";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const git = (...a) => execFileSync("git", ["-C", ROOT, ...a], { encoding: "utf8" });
const prof = { company: "bench", vaults: PROFILES.me.vaults };
const idOf = (name) => `v${prof.vaults.indexOf(name)}`;

// 直す前（master）の index() は login-core.mjs の中にあって export されていないので、関数の部分だけ取り出して動かす
async function loadMaster(ref, dir) {
  const src = git("show", `${ref}:claude/op-agent/login-core.mjs`);
  const pick = (name) => src.slice(src.indexOf(`function ${name}(`), src.indexOf("\n}\n", src.indexOf(`function ${name}(`)) + 3);
  const mod = join(dir, "master-index.mjs");
  writeFileSync(mod, `import { mkdirSync, readFileSync, writeFileSync, statSync } from "node:fs";
import { join } from "node:path";
const CACHE_TTL_MS = ${/CACHE_TTL_MS = ([^;]+);/.exec(src)[1]};
let NOW = Date.now; const homedir = () => HOME; let HOME = "";
export const setEnv = (h, now) => { HOME = h; NOW = now; };
${pick("mask")}
${pick("index").replace("Date.now()", "NOW()").replace("statSync(file).mtimeMs", "JSON.parse(readFileSync(file + '.mtime', 'utf8'))").replace("writeFileSync(file, JSON.stringify(items), { mode: 0o600 });", "writeFileSync(file, JSON.stringify(items), { mode: 0o600 }); writeFileSync(file + '.mtime', String(NOW()));")}
export { index };`);
  const m = await import(pathToFileURL(mod));
  // loginInner と同じ流れ: 一覧を引き、合う項目が無ければ取り直す。item get は金庫を名前で渡す
  return (op, match, home, now) => {
    m.setEnv(home, now);
    let c = match(m.index(prof, op));
    if (!c.length) c = match(m.index(prof, op, true));
    if (c.length === 1) op(["item", "get", c[0].id, "--vault", c[0].vault, "--reveal", "--format", "json"]);
    return c;
  };
}

async function loadNew(file, dir) {
  const mod = join(dir, `item-index-${Math.random().toString(36).slice(2)}.mjs`);
  writeFileSync(mod, file);
  const m = await import(pathToFileURL(mod));
  return (op, match, home, now) => {
    const c = m.findItems(prof, op, match, { dir: join(home, ".cache", "op-agent"), now });
    if (c.length === 1) op(["item", "get", c[0].id, "--vault", c[0].vaultId, "--reveal", "--format", "json"]);
    return c;
  };
}

// 偽の op。金庫の中身は呼び出しの途中で変える（新しい項目を足す）
function fakeOp(state) {
  return (argv) => {
    const vault = argv[argv.indexOf("--vault") + 1];
    const byId = (v) => /^v\d+$/.test(v);
    if (argv[0] === "vault") { state.req += 1; return JSON.stringify(prof.vaults.map((n) => ({ id: idOf(n), name: n }))); }
    if (argv[0] === "item" && argv[1] === "list") {
      state.req += byId(vault) ? 2 : 3;
      const name = byId(vault) ? prof.vaults[+vault.slice(1)] : vault;
      return JSON.stringify(state.sites.filter((s) => s.vault === name).map((s) => ({ id: s.id, title: s.id, urls: [{ href: `https://${s.host}/` }] })));
    }
    if (argv[0] === "item" && argv[1] === "get") { state.req += byId(vault) ? 1 : 3; return "{}"; }
    throw new Error(`想定外の呼び出し: ${argv[0]} ${argv[1]}`);
  };
}

// 1日の呼び出し（分）。普段使う4サイト・途中で足した項目・どの金庫にも無いサイト
const SITES = [
  { id: "s1", host: "a.example", vault: "Claude Agent" },
  { id: "s2", host: "b.example", vault: "Preferred Inc." },
  { id: "s3", host: "c.example", vault: "Macbee Planet Inc." },
  { id: "s4", host: "d.example", vault: "newCreator.org" },
];
const ADDED = { id: "s5", host: "e.example", vault: "Preferred Inc.｜[Ext] Sazae" };
function day() {
  const ev = [];
  const hours = { 6: 5, 7: 5, 8: 5, 10: 5, 11: 6, 16: 5 }; // 合計31回
  let k = 0;
  for (const [h, n] of Object.entries(hours)) for (let i = 0; i < n; i++) ev.push({ t: h * 60 + i * 12, host: SITES[k++ % 4].host });
  ev.find((e) => e.t === 10 * 60).add = true; ev.find((e) => e.t === 10 * 60).host = ADDED.host; // 10:00 に項目を足して、すぐ使う
  ev.find((e) => e.t === 11 * 60 + 36).host = "nowhere.example"; // 11:36 に項目の無いサイトを開く
  return ev;
}

async function run(label, impl) {
  const home = mkdtempSync(join(tmpdir(), "op-bench-"));
  const state = { req: 0, sites: [...SITES] };
  const op = fakeOp(state);
  const T0 = 1.8e12;
  const rows = [];
  try {
    for (const e of day()) {
      if (e.add) state.sites.push(ADDED);
      const before = state.req;
      const c = impl(op, (all) => all.filter((i) => i.urls.some((u) => u.includes(e.host))), home, () => T0 + e.t * 60e3);
      rows.push({ t: e.t, host: e.host, found: c.length, req: state.req - before });
    }
    // 次の日の12:00に1回（前の日の11:36の取り直しから1日たち、使い回しが切れたとき）
    const before = state.req;
    impl(op, (all) => all.filter((i) => i.urls.some((u) => u.includes("b.example"))), home, () => T0 + (24 * 60 + 12 * 60) * 60e3);
    rows.push({ t: "翌日12:00", host: "b.example", req: state.req - before });
  } finally { rmSync(home, { recursive: true }); }
  const total = rows.slice(0, -1).reduce((a, r) => a + r.req, 0);
  return { label, total, rows };
}

const dir = mkdtempSync(join(tmpdir(), "op-bench-mod-"));
try {
  const refs = process.argv.slice(2);
  const impls = refs.length ? [] : [
    ["直す前（origin/master）", await loadMaster("origin/master", dir)],
    ["PR #19（origin/op-read-limit）", await loadNew(git("show", "origin/op-read-limit:claude/op-agent/item-index.mjs"), dir)],
    ["この PR（作業中）", await loadNew(readFileSync(join(ROOT, "claude/op-agent/item-index.mjs"), "utf8"), dir)],
  ];
  const results = [];
  for (const [label, impl] of impls) results.push(await run(label, impl));
  const hdr = ["時刻", "サイト", ...results.map((r) => r.label)];
  console.log(hdr.join("\t"));
  results[0].rows.forEach((row, i) => {
    const t = typeof row.t === "number" ? `${String(Math.floor(row.t / 60)).padStart(2, "0")}:${String(row.t % 60).padStart(2, "0")}` : row.t;
    console.log([t, row.host, ...results.map((r) => r.rows[i].req)].join("\t"));
  });
  console.log(["1日（31回）の合計", "", ...results.map((r) => r.total)].join("\t"));
} finally { rmSync(dir, { recursive: true }); }
