# AI に GUI・メッセージを触らせる道具の選定（2026-12-22）

改野が知人から勧められたツール（cua-driver・Paseo・Ego lite・Proton Pass／Authenticator・Beeper）を、今の構成（Playwright＋会社別 Chrome＋`op-login`、`op-agent/README.md`）と比べて決めた記録。

## 決めたこと

| ツール | 判断 | 理由 |
|---|---|---|
| cua-driver（cua.ai） | 入れた（Mac mini・お試し） | Chrome の外のネイティブアプリ（Finder・システム設定・ファイル選択の画面など）を裏で操作できる。ブラウザは今の Playwright のまま（DOM で確実・会社別プロフィール・`login_fill` の安全策がそのまま使えるため） |
| Paseo（paseo.sh） | 入れた（Mac mini） | 複数の Claude Code／Codex を worktree ごとに並行させ、スマホ・Web・CLI から見られる。Claude Code は `claude` CLI をそのまま動かすので CLAUDE.md・hook・プランの枠が効く。Remote Control と役割が重なるので、しばらく並べて比べる |
| Beeper Desktop | 入れた（読むだけ） | 公式 MCP（`http://localhost:23373/v0/mcp`）で LINE・WhatsApp などを検索・読める。送信は取り消せず、会社と私用が1か所に集まるので、書き込み系ツールは `settings.json` の `permissions.deny` で止め、Beeper 側の承認でも「Allow sensitive actions」をオフにする |
| Ego lite | 入れない | Playwright＋`op-login` と役割が同じ。ログイン状態を1つにまとめる作りで、会社ごとに Chrome を分ける方針（全社ルール7）と合わない |
| Proton Pass | 入れない | エージェント用トークン（金庫を絞る・理由つき監査ログ）は良いが、1Password のサービスアカウントで同じことができている。移行は全社の金庫と Macbee の会社アカウントの作り直しになる。passkey を AI が使える仕組みは確認できなかった |
| Proton Authenticator | 入れない | ワンタイムコードは 1Password（`login_fill` の `otp: true`）で足りている |

## cua-driver の設定

- v0.82.1 を `/Applications/CuaDriver.app` に入れ、`~/.local/bin/cua-driver` にリンク。インストーラは中身を読んでから `--no-connect --no-modify-path --no-test` で実行した（Claude Code などへの自動登録をさせないため）。ダウンロードは SHA256SUMS と照合済み（cosign が無いので署名の検証はしていない）。
- テレメトリーは `cua-driver telemetry disable` でオフ（既定はオン）。
- お試し用の権限: `~/.cua-driver/trial-manifest.yaml`。`bounded` モードで Finder・システム設定・テキストエディットだけを触れるようにし、8時間で失効、30分操作がないと止まる。`standard`（既定）は確認なしで全アプリを触れるので、常用するときも manifest か policy で絞る。
- macOS のセキュリティ確認（管理者パスワード・プライバシーの許可など）への入力は、`standard`・`bounded` では cua-driver 自身が拒否する仕様。
- アクセシビリティと画面収録の許可は、本人がシステム設定で入れる（2026-12-22 時点で未許可。許可後に動作確認する）。

## Orca に登録した別の Claude アカウントで MCP を使う（2026-12-30）

- Orca はアカウントごとに `~/Library/Application Support/orca/claude-profiles/<id>/home` を `CLAUDE_CONFIG_DIR` にする。登録時に `~/.claude.json` の MCP・設定・CLAUDE.md（`@~/.claude/CLAUDE.md`）・skills が引き継がれるので、`op-login`・`playwright`・`multi-mcp` は手作業なしで使える。
- MCP を足すときは `claude mcp add -s user` で `~/.claude.json` に入れる。Orca の各プロフィールへは追加分が足される作り（アプリのコードで確認。実際の反映は未検証）。すぐ使いたいときは `CLAUDE_CONFIG_DIR=<home> claude mcp add -s user …` を直接打つ。
- `cua-driver` はこの日に MCP として3アカウントに登録した（`cua-driver mcp`）。つながる先は CLI と同じ常駐デーモンで、**`standard` モード＝確認なしで全アプリを触れる**。上の「常用するときは絞る」は未対応。Chrome・Beeper の操作に使っているので、お試し用 manifest（3アプリだけ）にはそのまま切り替えられない。
- `claude.ai` のコネクタ（Gmail・Todoist など）はアカウントに付くもので、引き継がれない。
- `multi-mcp` はどのアカウントでも会社で絞らず、全社を横断で見られるままにする（2026-12-30 改野判断。Macbee のアカウントだけ Macbee に絞る案は採らない。読んだ内容がそのアカウントの契約側の会話に入ることは伝えた上での判断）。

## 未検証（許可が入ったら確かめる）

- bounded で、manifest に無いアプリ（Slack など）が `bounded_resource_outside_manifest` で拒否されるか。
- ネイティブのパスワード欄（AXSecureTextField）の値が `get_window_state` に出ないか。Playwright の `browser_snapshot` には平文で出る既知の穴がある（`op-agent/README.md`）。
- 1Password の自動入力（`⌘\`）を cua-driver から押して、ネイティブアプリのログインを値を通さずに済ませられるか。
- Paseo の初回起動（Gatekeeper の確認待ちで止まっている）と、出先からつなぐ方法（Paseo の中継 か Tailscale か）の選択。
- Beeper のログインと MCP の承認（読むだけ）。LINE はクラウド中継のみだった時期があり、今の対応状況は未確認。

## 戻し方

- cua-driver: `/bin/bash -c "$(curl -fsSL https://cua.ai/driver/uninstall.sh)"`（中身を読んでから実行する）
- Paseo: `brew uninstall --cask paseo`
- Beeper: `brew uninstall --cask beeper` と `claude mcp remove beeper -s user`
