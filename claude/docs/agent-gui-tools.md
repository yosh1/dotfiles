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

## agent-browser を足した（2027-01-01）

きっかけは X の投稿（agent-browser・browser-use CLI・ego-browser・素の CDP の使い分け）。改野「どんどん進めて」で導入。

| 用途 | 道具 |
|---|---|
| 開発中の画面の動作確認 | **agent-browser 0.45.1**（使い捨てのブラウザ） |
| ログイン済みの業務画面 | Playwright MCP ＋ `op-login`、または `agent-browser connect company` |
| 性能・通信の細かい調査 | まず agent-browser の `vitals`・`profiler`・`network`。足りないときだけ Chrome DevTools MCP |
| Chrome の外のアプリ | cua-driver |

入れなかったもの: browser-use（ログイン済み Chrome を AI の書いた Python で動かす。今の構成と重なり、操作を絞りにくい）／Ego lite（上の表のとおり）。

### 実測（150行の表と、500 を返す保存ボタンのダミーページ。各1回・文字数）

| | Playwright MCP 0.0.86 | agent-browser 0.45.1 |
|---|---|---|
| 画面全体の読み取り | 39,500 | 23,769（`-i`）／28,739（全体） |
| 保存のクリック | 325（エラーは件数だけ） | 99（`GET /api 500` まで出る） |
| 入力済みパスワード | 平文で出る | `••••`（`get value` では平文） |

- 作者の「トークン 5〜50 倍減」は、毎回画面全体を読み直す使い方と比べたとき。Playwright もクリックでは全体を返さず、`browser_find` なら 284 字で済む。
- `--observe` は基準を `snapshot -i --delta` で取ると、「保存に失敗 500」という文言の変化を `unchanged` と返した。基準は `-i` なしで取る。
- 実案件でのトークン削減量は未検証。

### 制限より自由度を優先（2027-01-01 改野「いや、自由度とか優先で」）

最初は、接続とログインの持ち込みを全部断るラッパーと、直接起動を止める hook（`guard-agent-browser.py`）を入れたが、同じ日に外した。上の表は目安で、仕事に合うほうを使ってよい。

- 本体は `claude/agent-browser/`（版を固定）。PATH にあるのは薄いラッパー `claude/bin/agent-browser` で、セッション名・Chrome の場所・タブの固定の既定値を足すだけ。フラグと環境変数の指定が優先される。
- `agent-browser connect company`（または `--cdp company`）で、今のフォルダの会社の Chrome につながる。Chrome が動いていないときは、Playwright MCP を1回使うと立ち上がる。
- つなぐときは `AGENT_BROWSER_PIN_TAB=1` を付けるので、自分用の新しいタブで動き、開いているタブを奪わない（使い捨ての Chrome で確認）。`close` しても Chrome は落ちず、自分のタブは残るので、先に `tab close` する。
- Chrome が再起動したあとに `tab_gone` と出たら、`agent-browser tab new <url>` でつなぎ直す。
- 残した制限は1つ: 会社のフォルダから**別の会社の** Chrome のポートへはつながない（全社ルール7）。`me/`・`dotfiles/`・作業場の直下からは全部つなげる。
- 版を上げるとき: `package.json` を直して `npm install --ignore-scripts`、`python3 -m unittest discover -s claude/tests`。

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

- Orca の各プロフィールの `settings.json` は symlink ではなくコピー。hook や許可を足したら各プロフィールにも足す（Orca が自動で写すかは未確認）。

## 未検証（許可が入ったら確かめる）

- bounded で、manifest に無いアプリ（Slack など）が `bounded_resource_outside_manifest` で拒否されるか。
- ネイティブのパスワード欄（AXSecureTextField）の値が `get_window_state` に出ないか。Playwright の `browser_snapshot` には平文で出る既知の穴がある（`op-agent/README.md`）。
- 1Password の自動入力（`⌘\`）を cua-driver から押して、ネイティブアプリのログインを値を通さずに済ませられるか。
- Paseo の初回起動（Gatekeeper の確認待ちで止まっている）と、出先からつなぐ方法（Paseo の中継 か Tailscale か）の選択。
- Beeper のログインと MCP の承認（読むだけ）。LINE はクラウド中継のみだった時期があり、今の対応状況は未確認。

## 戻し方

- cua-driver: `/bin/bash -c "$(curl -fsSL https://cua.ai/driver/uninstall.sh)"`（中身を読んでから実行する）
- Paseo: `brew uninstall --cask paseo`
- agent-browser: `rm ~/.local/bin/agent-browser`
- Beeper: `brew uninstall --cask beeper` と `claude mcp remove beeper -s user`
