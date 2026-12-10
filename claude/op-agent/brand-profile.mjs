// 会社ごとの Chrome のプロフィールに名前を付ける（右上のアイコンとウィンドウ名に出る）（Sill などで画面を見たとき、どの会社のウィンドウか分かるように）。
// Chrome が動いていると設定が上書きされるので、playwright-mcp.sh が起動の直前に呼ぶ。
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { profileOf } from "./profiles.mjs";

const p = profileOf(process.argv[2] || process.cwd());
// テーマ色（browser.theme.user_color）は Chrome が起動時に消したので付けない（2026-12-10 確認）

function patch(file, fn) {
  let j = {};
  try { j = JSON.parse(readFileSync(file, "utf8")); } catch {}
  fn(j);
  writeFileSync(file, JSON.stringify(j));
}
const set = (o, path, v) => { const k = path.split("."); let x = o; for (const s of k.slice(0, -1)) x = x[s] ??= {}; x[k.at(-1)] = v; };

mkdirSync(join(p.userDataDir, "Default"), { recursive: true });
const name = `Claude ${p.company}`;
patch(join(p.userDataDir, "Default", "Preferences"), (j) => {
  set(j, "profile.name", name);
});
patch(join(p.userDataDir, "Local State"), (j) => {
  set(j, "profile.info_cache.Default.name", name);
  set(j, "profile.info_cache.Default.is_using_default_name", false);
});
console.log(name);
