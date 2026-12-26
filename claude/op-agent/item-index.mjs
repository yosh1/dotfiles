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

function fetchItems(prof, op) {
  // 金庫を名前で指定すると1回の op が3回に数えられるので、ID に直してから使う
  const ids = new Map(JSON.parse(op(["vault", "list", "--format", "json"])).map((v) => [v.name, v.id]));
  const items = [];
  let failed = 0;
  for (const vault of prof.vaults) {
    const vaultId = ids.get(vault);
    if (!vaultId) continue; // サービスアカウントにまだ権限が無い金庫は飛ばす
    let list;
    try {
      list = JSON.parse(op(["item", "list", "--vault", vaultId, "--categories", "Login", "--format", "json"]));
    } catch (e) {
      if (e instanceof LimitError) throw e;
      failed++;
      continue;
    }
    for (const i of list) {
      items.push({ id: i.id, vault, vaultId, title: i.title, account: mask(i.additional_information), urls: (i.urls || []).map((u) => u.href).filter(Boolean) });
    }
  }
  return { items, failed };
}

// match(items) が候補を返す。一覧が古いか、候補が無いか、refresh のときだけ取り直す。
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
  const found = saved ? match(saved.items) : [];
  // 一部の金庫が読めなかった一覧は、下限の間隔が過ぎたら取り直す
  const fresh = saved && now() - saved.at < (saved.partial ? MIN_INTERVAL_MS : TTL_MS);
  if (fresh && found.length && !refresh) return found;

  const last = read(stateFile);
  if (last && now() - last.at < MIN_INTERVAL_MS) {
    if (found.length) return found;
    if (last.limited) throw new LimitError();
    if (saved || last.ok) return [];
    throw new LoginError("1Password の項目一覧を直前に取れなかったので、まだ取り直しません（間隔の下限は10分）");
  }

  write(stateFile, { at: now() }); // 先に書く。ほかのセッションが同時に取り直さないように
  try {
    const { items, failed } = fetchItems(prof, op);
    write(stateFile, { at: now(), ok: !failed });
    if (!items.length) {
      if (failed) throw new LoginError("1Password の項目一覧を取れませんでした");
      return found; // 空の一覧は保存しない
    }
    write(file, { at: now(), partial: failed > 0, items });
    return match(items);
  } catch (e) {
    if (e instanceof LimitError) write(stateFile, { at: now(), limited: true });
    if (found.length) return found; // 古い一覧に候補があれば、それで続ける
    throw e;
  }
}
