#!/usr/bin/env node
// op-login の MCP サーバー（stdio・依存なし）。Claude Code に `op-login` として登録する。
// 会社は Claude Code を起動したディレクトリで決まる（profiles.mjs）。値は返さない。
import { createInterface } from "node:readline";
import { login, LoginError } from "./login-core.mjs";
import { profileOf } from "./profiles.mjs";

const TOOLS = [
  {
    name: "login_candidates",
    description: "Playwright で開いている今のページのドメインに合う、1Password のログイン候補（名前と ID だけ）を返す。",
    inputSchema: {
      type: "object",
      properties: {
        url_contains: { type: "string", description: "対象のタブを URL の一部で選ぶ（省略時は前面のタブ）" },
        refresh: { type: "boolean", description: "1Password に項目を足した・直した直後だけ true。一覧（1日使い回す）を取り直す。読み取り回数を多く使い、10分に1回まで" },
      },
    },
  },
  {
    name: "login_fill",
    description:
      "Playwright で開いている今のページのログイン欄に、1Password の ID・パスワード（otp=true ならワンタイムコード）を入れる。" +
      "ページのドメインに合う項目しか入れない。値は返さない。ID とパスワードが別画面のサイトは、次へ進んでからもう一度呼ぶ。" +
      "submit=true で Enter まで押す。パスワードを会話に書いたり、ほかの方法で取り出したりしないこと。",
    inputSchema: {
      type: "object",
      properties: {
        item: { type: "string", description: "候補が複数のときの ID か名前" },
        otp: { type: "boolean", description: "ワンタイムコード（TOTP）を入れる" },
        submit: { type: "boolean", description: "入れたあと Enter を押す" },
        url_contains: { type: "string", description: "対象のタブを URL の一部で選ぶ" },
      },
    },
  },
];

const send = (m) => process.stdout.write(JSON.stringify(m) + "\n");
const text = (o, isError = false) => ({ content: [{ type: "text", text: JSON.stringify(o, null, 1) }], isError });

async function call(name, a = {}) {
  try {
    if (name === "login_candidates") return text(await login({ list: true, refresh: !!a.refresh, urlContains: a.url_contains }));
    if (name === "login_fill") return text(await login({ item: a.item, otp: !!a.otp, submit: !!a.submit, urlContains: a.url_contains }));
    return text({ error: `unknown tool ${name}` }, true);
  } catch (e) {
    return text({ error: e.message, ...(e instanceof LoginError ? e.extra : {}) }, true);
  }
}

const rl = createInterface({ input: process.stdin });
rl.on("line", async (line) => {
  let msg;
  try { msg = JSON.parse(line); } catch { return; }
  const { id, method, params } = msg;
  if (id === undefined) return; // 通知には返さない
  if (method === "initialize") {
    const p = profileOf(process.cwd());
    return send({
      jsonrpc: "2.0", id,
      result: {
        protocolVersion: params?.protocolVersion || "2025-06-18",
        capabilities: { tools: {} },
        serverInfo: { name: "op-login", version: "1.0.0" },
        instructions: `ログイン画面では login_fill を使う（会社: ${p.company}）。パスワードを会話・ファイル・コマンドに書かない。`,
      },
    });
  }
  if (method === "tools/list") return send({ jsonrpc: "2.0", id, result: { tools: TOOLS } });
  if (method === "tools/call") return send({ jsonrpc: "2.0", id, result: await call(params?.name, params?.arguments) });
  if (method === "ping") return send({ jsonrpc: "2.0", id, result: {} });
  send({ jsonrpc: "2.0", id, error: { code: -32601, message: `method not found: ${method}` } });
});
