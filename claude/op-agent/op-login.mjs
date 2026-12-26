#!/usr/bin/env node
// op-login（CLI）。中身は login-core.mjs。Claude からは MCP（op-login-mcp.mjs）を使い、これは手で試すとき用。
//   op-login [--list] [--item <名前|ID>] [--otp] [--submit] [--refresh] [--url <一部>]
import { login, LoginError } from "./login-core.mjs";

const args = process.argv.slice(2);
const flag = (n) => args.includes(n);
const opt = (n) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : undefined; };

try {
  const r = await login({ list: flag("--list"), otp: flag("--otp"), submit: flag("--submit"), refresh: flag("--refresh"), item: opt("--item"), urlContains: opt("--url") });
  console.log(JSON.stringify(r, null, 1));
  process.exit(0);
} catch (e) {
  console.log(JSON.stringify({ error: e.message, ...(e instanceof LoginError ? e.extra : {}) }, null, 1));
  process.exit(2);
}
