// 会社ごとの Chrome プロフィール・CDP ポート・1Password の金庫・サービスアカウント。
// Claude Code を起動したディレクトリ（~/Documents/github/<会社>/...）で決める。全社ルール7（資産を共用しない）のため。
// `node profiles.mjs [dir]` で「会社 ポート プロフィールのパス」を1行で出す（playwright-mcp.sh が使う）。
import { realpathSync } from "node:fs";
import { homedir } from "node:os";
import { join, relative, sep } from "node:path";

export const ACCOUNT = "my.1password.com";

// vaults: サービスアカウントに読み取りだけを許す金庫。空なら op-login は使えない（ブラウザ操作だけ）。
// writeVaults: 承認なしで新規保存（op item create）してよい金庫。無ければ vaults と同じ（setup-write.sh が読む）。
export const PROFILES = {
  // 改野個人（me/ など）は全部の金庫を読む（2026-12-10 改野指示。Private はサービスアカウントが読めない仕様）。会社のセッションは自社の金庫だけ
  me: {
    port: 9333,
    writeVaults: ["Claude Agent"], // 承認なしの新規保存は個人の金庫だけ。会社の金庫への保存は、その会社のディレクトリで行う（2027-01-01）
    vaults: [
      "Claude Agent", "Preferred Inc.", "Preferred Inc.｜IT", "Preferred Inc.｜Slow Rush Coffee",
      "Preferred Inc.｜みやび不動産", "Preferred Inc.｜[Ext] CORES", "Preferred Inc.｜[Ext] Sazae", "Preferred Inc.｜管理者",
      "AIO総研", "AIO総研｜管理者", "Macbee Planet Inc.", "Q2A Inc.", "newCreator Inc.",
      "newCreator.org", "newCreator.org｜日本数学検定協会", "Archive｜XTEM（売却済）",
    ],
  },
  // 「｜管理者」の金庫は会社のセッションには入れない
  "preferred-inc": {
    port: 9341,
    vaults: [
      "Preferred Inc.", "Preferred Inc.｜IT", "Preferred Inc.｜Slow Rush Coffee", "Preferred Inc.｜みやび不動産",
      "Preferred Inc.｜[Ext] CORES", "Preferred Inc.｜[Ext] Sazae",
    ],
  },
  aiosoken: { port: 9342, vaults: ["AIO総研"] },
  macbee: { port: 9343, vaults: ["Macbee Planet Inc."] },
  q2a: { port: 9344, vaults: ["Q2A Inc.", "newCreator Inc."] }, // Q2A（旧 株式会社ニュークリエイター）
  "newcreator-org": { port: 9345, vaults: ["newCreator.org", "newCreator.org｜日本数学検定協会"] },
  "v4w-llc": { port: 9346, vaults: [] },
  "preferred-agency": { port: 9347, vaults: [] },
};

// ディレクトリ名の別名（Mac mini は q2a-inc で clone している）
const ALIASES = { "q2a-inc": "q2a" };

export function companyOf(dir = process.cwd()) {
  let real = dir;
  try { real = realpathSync(dir); } catch {}
  const root = join(homedir(), "Documents", "github");
  const rel = relative(root, real);
  if (!rel || rel.startsWith("..")) return "me";
  const top = rel.split(sep)[0];
  const name = ALIASES[top] || top;
  return PROFILES[name] ? name : "me"; // me/・dotfiles/・作業場の直下などは改野個人
}

export function profileOf(dir) {
  const company = companyOf(dir);
  const p = PROFILES[company];
  return {
    company,
    port: p.port,
    vaults: p.vaults,
    userDataDir: join(homedir(), ".playwright-mcp-profiles", company),
    keychainService: `op-sa-claude-${company}`,
    cdp: `http://127.0.0.1:${p.port}`,
  };
}

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("profiles.mjs")) {
  const p = profileOf(process.argv[2] || process.cwd());
  console.log(`${p.company} ${p.port} ${p.userDataDir}`);
}
