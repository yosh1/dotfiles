// 実行: node --test claude/tests/op-agent.test.mjs  （偽の op を使う。1Password・キーチェーン・Chrome にはつながない）
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { findItems, LimitError, MIN_INTERVAL_MS, runner, TTL_MS } from "../op-agent/item-index.mjs";

const AGENT = fileURLToPath(new URL("../op-agent/", import.meta.url));
const temp = (t) => { const d = realpathSync(mkdtempSync(join(tmpdir(), "op-agent-test-"))); t.after(() => rmSync(d, { recursive: true })); return d; };
const prof = { company: "test", vaults: ["A", "B", "権限なし"] };

function setup(t) {
  const s = { dir: temp(t), calls: [], clock: 1e12, fail: null, items: { idA: [{ id: "i1", title: "Site", additional_information: "yoshi@example.com", urls: [{ href: "https://a.example" }], secret: "SECRET" }], idB: [] } };
  s.op = (argv) => {
    s.calls.push(argv.join(" "));
    s.fail?.(argv);
    if (argv[0] === "vault") return JSON.stringify([{ id: "idA", name: "A" }, { id: "idB", name: "B" }, { id: "idX", name: "対象外" }]);
    return JSON.stringify(s.items[argv[argv.indexOf("--vault") + 1]]);
  };
  s.find = (title, o = {}) => findItems(prof, s.op, (all) => all.filter((i) => i.title === title), { dir: s.dir, now: () => s.clock, ...o });
  s.file = join(s.dir, "items-test.json");
  return s;
}
const limit = () => { throw new LimitError(); };

// 2026-12-27: 金庫を絞って取り直すようにしたので、PR #19 の版より呼び出しが減る（テスト1・2・4の回数を直した）
test("一覧は1日使い回し、金庫は ID で指定し、値は保存しない", (t) => {
  const s = setup(t);
  assert.equal(s.find("Site")[0].vaultId, "idA");
  assert.deepEqual(s.calls.map((c) => c.replace(/ --categories.*| --format.*/, "")), ["vault list", "item list --vault idA"], "見つかった金庫で止める");
  s.clock += TTL_MS - 1; s.find("Site"); assert.equal(s.calls.length, 2);
  s.clock += 2; s.find("Site");
  assert.deepEqual(s.calls.slice(2).map((c) => c.replace(/ --categories.*/, "")), ["item list --vault idA"], "古くなったら合う項目の金庫だけ。金庫の ID は引き直さない");
  const raw = readFileSync(s.file, "utf8");
  assert.doesNotMatch(raw, /SECRET|yoshi@/); assert.match(raw, /yo\*\*\*@example\.com/);
  assert.doesNotMatch(raw, /対象外|idX/, "会社の金庫でないものの名前・ID は残さない");
  assert.equal(statSync(s.file).mode & 0o777, 0o600);
});

test("合う項目が無ければ取り直すが、10分に1回まで", (t) => {
  const s = setup(t); s.find("Site");
  s.clock += 1; assert.deepEqual(s.find("New"), []); assert.equal(s.calls.length, 3, "直後でも、まだ取っていない金庫（B）だけは1回取る");
  assert.deepEqual(s.find("New"), []); assert.equal(s.calls.length, 3, "直後は取り直さない");
  s.clock += MIN_INTERVAL_MS; s.items.idA.push({ id: "i2", title: "New", urls: [] });
  assert.equal(s.find("New")[0].id, "i2"); assert.equal(s.calls.length, 4, "取ってから長い金庫（A）から見て、見つかったら止める");
  s.find("Site", { refresh: true }); assert.equal(s.calls.length, 4, "refresh も下限を守る");
  s.clock += MIN_INTERVAL_MS; s.find("Site", { refresh: true }); assert.equal(s.calls.length, 6, "refresh は全部の金庫");
});

test("上限のときは上限と返し、一覧を空で上書きしない・くり返し呼ばない", (t) => {
  const s = setup(t); s.fail = limit;
  assert.throws(() => s.find("Site"), LimitError); assert.ok(!existsSync(s.file));
  assert.throws(() => s.find("Site"), LimitError); assert.equal(s.calls.length, 1);
  s.fail = null; s.clock += MIN_INTERVAL_MS; s.find("Site");
  const before = readFileSync(s.file, "utf8");
  s.clock += TTL_MS + 1; s.fail = (a) => a[0] === "item" && limit();
  assert.equal(s.find("Site").length, 1, "古い一覧に候補があれば使う");
  assert.throws(() => s.find("New"), LimitError);
  assert.equal(readFileSync(s.file, "utf8"), before);
});

test("取れなかった金庫は前の一覧を残し、全部失敗なら保存しない", (t) => {
  const s = setup(t); s.items.idB = [{ id: "i2", title: "BSite", urls: [] }];
  s.find("BSite"); assert.equal(s.calls.length, 3);
  s.clock += TTL_MS + 1; s.fail = (a) => { if (a.includes("idB")) throw new Error("x"); };
  assert.equal(s.find("BSite").length, 1, "取り直しに失敗しても前の一覧で続ける");
  assert.match(readFileSync(s.file, "utf8"), /BSite/);
  s.fail = null; s.clock += MIN_INTERVAL_MS; const n = s.calls.length; s.find("BSite");
  assert.deepEqual(s.calls.slice(n).map((c) => c.split(" --")[0]), ["vault list", "item list"], "失敗のあとは金庫の ID を引き直す（作り直された金庫に備える）");
  const u = setup(t); u.fail = (a) => { if (a[0] === "item") throw new Error("x"); };
  assert.throws(() => u.find("Site"), /取れませんでした/); assert.ok(!existsSync(u.file));
  assert.throws(() => u.find("Site"), /まだ取り直しません/);
  const e = setup(t); e.items.idA = [];
  assert.deepEqual(e.find("Site"), []); assert.ok(!existsSync(e.file), "0件の一覧は保存しない");
});

test("項目があった金庫が急に0件を返したら、前の一覧を残す", (t) => {
  const s = setup(t); s.find("Site");
  s.clock += TTL_MS + 1; s.items.idA = [];
  assert.equal(s.find("Site").length, 1);
  assert.match(readFileSync(s.file, "utf8"), /"i1"/);
});

test("合う項目が無いとき、見つかった金庫で止める。どこにも無ければ全部見る", (t) => {
  const s = setup(t);
  const p5 = { company: "five", vaults: ["A", "B", "C", "D", "E"] };
  s.items = { idA: [], idB: [], idC: [{ id: "c1", title: "C", urls: [] }], idD: [], idE: [] };
  const op = (argv) => { s.calls.push(argv.join(" ")); if (argv[0] === "vault") return JSON.stringify(["A", "B", "C", "D", "E"].map((n) => ({ id: `id${n}`, name: n }))); return JSON.stringify(s.items[argv[argv.indexOf("--vault") + 1]]); };
  const f = (title) => findItems(p5, op, (all) => all.filter((i) => i.title === title), { dir: s.dir, now: () => s.clock });
  assert.equal(f("C")[0].id, "c1"); assert.equal(s.calls.length, 4, "vault list と A・B・C");
  s.clock += MIN_INTERVAL_MS; assert.deepEqual(f("無い"), []); assert.equal(s.calls.length, 9, "どこにも無ければ5つとも");
  s.clock += 1; assert.deepEqual(f("無い"), []); assert.equal(s.calls.length, 9, "続けては取り直さない");
  assert.equal(f("C").length, 1); assert.equal(s.calls.length, 9);
});

test("起動直後に別の金庫のサイトを続けて開いても、まだ取っていない金庫は見る（上限のときは見ない）", (t) => {
  const s = setup(t); s.items.idB = [{ id: "i2", title: "BSite", urls: [] }];
  s.find("Site"); assert.equal(s.calls.length, 2);
  s.clock += 1; assert.equal(s.find("BSite")[0].id, "i2"); assert.equal(s.calls.length, 3, "B だけ取る");
  const u = setup(t); u.find("Site"); u.clock += MIN_INTERVAL_MS;
  u.fail = limit; assert.throws(() => u.find("無い"), LimitError);
  const n = u.calls.length; u.fail = null; u.clock += 1;
  assert.throws(() => u.find("無い"), LimitError); assert.equal(u.calls.length, n, "上限のあとは10分たつまで何も呼ばない");
});

test("PR #19 の形の一覧を引き継ぐ", (t) => {
  const s = setup(t);
  mkdirSync(s.dir, { recursive: true });
  writeFileSync(s.file, JSON.stringify({ at: s.clock, partial: false, items: [{ id: "i1", vault: "A", vaultId: "idA", title: "Site", urls: [] }] }));
  assert.equal(s.find("Site")[0].id, "i1"); assert.equal(s.calls.length, 0);
});

// 本物の op の場所だけ偽物に差し替えた op-shim.sh の写しを使う
function shim(t, body = 'echo "args:$*"') {
  const home = temp(t), agent = join(home, "agent"), bin = join(home, "bin");
  mkdirSync(agent); mkdirSync(bin);
  cpSync(join(AGENT, "profiles.mjs"), join(agent, "profiles.mjs"));
  const src = readFileSync(join(AGENT, "op-shim.sh"), "utf8");
  const real = join(bin, "real-op");
  const out = src.replace("REAL=/opt/homebrew/bin/op\n", `REAL=${real}\n`);
  assert.notEqual(out, src);
  writeFileSync(join(agent, "op-shim.sh"), out, { mode: 0o755 });
  writeFileSync(real, `#!/bin/bash\n${body}\n`, { mode: 0o755 });
  writeFileSync(join(bin, "security"), "#!/bin/bash\necho ops_FAKETOKEN\n", { mode: 0o755 });
  const env = { HOME: home, USER: "u", PATH: `${bin}:${join(process.execPath, "..")}:/usr/bin:/bin` };
  const log = join(home, ".cache/op-agent/calls.log");
  return {
    home, log, path: join(agent, "op-shim.sh"),
    run: (args, extra = {}, o = {}) => spawnSync(join(agent, "op-shim.sh"), args, { encoding: "utf8", cwd: home, env: { ...env, ...extra }, ...o }),
    lines: () => existsSync(log) ? readFileSync(log, "utf8").trim().split("\n") : [],
  };
}

test("op-shim: 時刻・サブコマンド・呼び出し元だけを残す", (t) => {
  const s = shim(t, 'cat; echo "args:$*"');
  const r = s.run(["read", "op://VAULTX/ITEMX/password"], { CLAUDECODE: "1" }, { input: "stdin\n" });
  assert.equal(r.stdout, "stdin\nargs:read op://VAULTX/ITEMX/password\n"); assert.equal(r.stderr, "");
  s.run(["item", "get", "ITEMX", "--vault", "VAULTX"], { AI_AGENT: "1" });
  s.run(["item", "ITEMX"], { OP_SERVICE_ACCOUNT_TOKEN: "ops_FAKETOKEN" });
  s.run(["--account", "ITEMX", "read"], { OP_SERVICE_ACCOUNT_TOKEN: "ops_FAKETOKEN", OP_AGENT_CALLER: "op-login" });
  const l = s.lines().map((x) => x.split("\t"));
  assert.deepEqual(l.map((x) => x[1]), ["read", "item get", "item", "other"]);
  for (const x of l) { assert.equal(x.length, 3); assert.match(x[0], /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d{4}$/); }
  assert.match(l[0][2], /^claude\/node ~$/); assert.match(l[3][2], /^op-login\//);
  assert.doesNotMatch(readFileSync(s.log, "utf8"), /VAULTX|ITEMX|op:\/\/|FAKETOKEN/);
  assert.equal(statSync(s.log).mode & 0o777, 0o600);
});

test("op-shim: 本人のログインの分は残さない・記録できなくても op は動く", (t) => {
  const s = shim(t);
  s.run(["read", "x"]); s.run(["item", "create"], { CLAUDECODE: "1" }); s.run(["read", "x", "--account", "corp.1password.com"], { CLAUDECODE: "1" });
  assert.deepEqual(s.lines(), []);
  writeFileSync(join(s.home, ".cache"), "ディレクトリではない");
  const r = s.run(["read", "x"], { CLAUDECODE: "1" });
  assert.equal(r.status, 0); assert.equal(r.stdout, "args:read x\n"); assert.equal(r.stderr, "");
});

test("runner: 上限のエラーを見分ける", (t) => {
  const s = shim(t, 'if [ "$1" = vault ]; then echo "[ERROR] Too many requests. Your client has been rate-limited." >&2; else echo "[ERROR] not found" >&2; fi; exit 1');
  const home = process.env.HOME; process.env.HOME = s.home; t.after(() => { process.env.HOME = home; });
  const op = runner(s.path, "ops_FAKETOKEN");
  assert.throws(() => op(["vault", "list"]), LimitError);
  assert.throws(() => op(["item", "get", "x"]), (e) => !(e instanceof LimitError) && /not found/.test(e.message));
});
