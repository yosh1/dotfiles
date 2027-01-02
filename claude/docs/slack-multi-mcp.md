# Slack を multi-mcp に一本化した理由（2026-12-09）

`~/.claude/CLAUDE.md` の「Slack」節から移した経緯。構成を変える前に読むこと。

- トークンは User OAuth（`xoxp`）。`~/slack-mcp-setup/<ws>.env` に置き、multi-mcp が `env_file` で読む。Bot token（`xoxb`）は `search.messages` を呼べず検索不可。
- Slack 公式ホスト版 `https://mcp.slack.com/mcp` は1アカウント1ワークスペースで、Claude Code は URL で重複排除するため複数登録できない。
- `@modelcontextprotocol/server-slack` はアーカイブ済み。未修正の CVE-2025-34072（CVSS 9.3）があり使用しないこと。
- korotovsky/slack-mcp-server を会社ごとに5本立てていたが、ツール数が多く、トークンも multi-mcp と二重に使っていたので一本化した（2026-12-09 改野指示）。再登録手順とトークン検証は `~/slack-mcp-setup/README.md`。
- 投稿を許可しているチャンネル（2026-12-10 時点）: preferred は `#manage_jp0003-yuki-koyama`（2026-12-10 追加）・`#slowrush`・`#manage_jp0031-hideyuki_kojima`（2026-12-11 追加）、aiosoken は `#cl_nextstan`・`#ext_右腕ダイレクト`・`#cl_taiyo-yuden`（2026-12-11 追加・改野「社内向けはどんどん進めて」）、macbee は `#pj-れじゅもん`・`#group-data-management` ほか計3つ。正本は `~/.config/multi-mcp/config.yaml` の `metadata.post_channels`。
- `slack_post` は手元の stdio 版だけにあり、Cloudflare Workers 版には無い。
- 2026-12-11: 手元の `dist` が 12/9 の投稿機能の前のビルドのままで `slack_post` が出ておらず、`config.yaml` にも `post_channels` が1つも無かった（上の一覧は実際の設定と合っていなかった）。`npm run build` し直し、macbee に `#pj-経理自動化`（C0BV2B7PQ5S）だけを足した。ほかのチャンネルは改野の確認後に足す。設定を変えたら `/mcp` で再接続。
- 2026-12-11: macbee に正田さんとの DM（D0BF7HM5P7F）を足した（改野「送れるようにして」。カンパニーブレインの自動投稿用の接続を知らせるため）。DM も `post_channels` に ID を書けば投稿できる。
- 2026-12-21: 正田さん（Macbee 社長）との DM は、改野が文面を見なくても Claude が返信してよい（改野「正田さんは社長なので DM なら OK、返信もどんどん進めて」）。AI検定の話も含む。
- 2026-12-11: macbee に `#pj-moja-aiプロジェクト`（C0CHWJ5LRLY）を足した（改野「送るとかもやって」。MOJA へ Premiere 用データの案内と質問を送るため。社外の MOJA の方が入っているチャンネル）。`slack_post` は文字だけで、ファイルは添付できない。
- 2026-12-11: preferred に `#dev`（C05CQ35ND0F）を足した（改野「送るのも」。開発の進め方の告知）。このセッションは `/mcp` で再接続していなかったので、`dist/src/index.js` を stdio で1回起動して `slack_post` を呼んだ（許可チャンネルの検査は同じく効く）。
- 2026-12-11: preferred に `#ext_c-suitez`（C0CDZ1SPY2J）を足した（改野「どんどん送って」。東税理士〈Slack Connect〉への決算の回答）。Slack Connect のチャンネルでも xoxp の `slack_post` で投稿できた。今回も `/mcp` 再接続の代わりに `dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-11: newcreator-org に富山さま（数検 情シス）との DM（D0C4T3ZL58W）を足した（改野「返信もして」。不正アクセス対応の返信）。newcreator-org に post_channels を置いたのはこれが初めて。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-25: newcreator-org の富山さま DM（D0C4T3ZL58W）を `post_channels` に入れ直した。12/11 に足した設定が消えて空になっていた（理由は未確認）。今回も `/mcp` で再接続せずに、`dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-11: 全5ワークスペースの自分用 DM（preferred D047R51SN5S・q2a D05JPPBJVDH・aiosoken D09BZN2SYJ0・newcreator-org DL60ZJQ84・macbee D0B700W0D8Q）を足した。slack-agent（メンション・DM・スレッド返信を返信案つきで自分用 DM に貼る常駐）の通知先。q2a に post_channels を置いたのはこれが初めて。詳細は `me/dev/multi-mcp/docs/slack-ai.md`。
- 2026-12-13: q2a に #pj（C06F36X510S）を足した。小山さんへの町雀（Apple の API キー・アプリ作成）の依頼を送るため（改野「送って」「dmじゃなくていいよ」）。反映には `/mcp` でつなぎ直しが要る。
- 2026-12-11: macbee に藤崎さんとの DM（D0CR5SN0E7R）を足した（改野「どんどん進めて」。Chatwork の蓄積〈BQ〉のビューと閲覧権限を頼むため）。DM が無い相手は `conversations.open` で ID を取ってから足す。
- 2026-12-11: preferred に `#manage_jp0010`（C07HEH5JLLT・川合さん）・`#manage_jp0029`（C0BDWMP1BN3・後藤さん）・`#manage_jp0003`（C0CEZG1FFBQ・小山さん）を足した（改野「どんどん送って」。不在中の進め方の連絡）。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-13: aiosoken に `#_board`（C09BP7WV71V）・`#cl_babelmethod`（C0BJUAR3TD2）・`#cl_horizon-kankyou-sc`（C0CGQ089LBU）を足した（改野承認。齊藤さん・鈴木さん・奥田さんへの引き継ぎの連絡）。aiosoken に post_channels を置いたのはこれが初めて（9行目の一覧の `#cl_nextstan` などは設定に入っていなかった）。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-14: preferred に `#ext_guel`（C0BNXL7DQ3D・Slack Connect）を足した（改野「それで送って」。12/15 定例のお休みの連絡）。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-14: macbee に `#pj-mv-claude`（C0AMQG5SUKZ）を足した（改野「どんどん進めて本番反映まで」。Chatwork コネクタの利用者へ、カンパニーブレインが蓄積を読むお知らせ。コネクタの案内もこのチャンネルだった）。
- 2026-12-15: macbee に `#pj-ai法務開発`（C0BEFDQNHC1）を足した（改野「本番に出してから送って」。法務AI の改修案への白濱さんへの返信）。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-21: preferred に `#ext_microcms`（C05FAE2CYR5・Slack Connect）を足した（改野「どんどん進めて」。AI EXPO NEO 事前打ち合わせのリスケ依頼を中嶋さまへ）。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-17: macbee に `#help-corporate-it`（C043P3NFB9U）・`#group-x-general`（C078R8R8P2P）・`#pj-gmoai自動化`（C0C5VURTMDL）を足した（改野承認。上山さん・松倉さん・井上さんへの返信）。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-18: macbee に二木さん（CIT）との DM（D0CPYH278RH）を足した（改野「どんどんすすめて、送るものは送って」。セキュリティ相談の返信。再接続前だったので今回は Slack の Web 画面から送った）。
- 2026-12-18: macbee に武田さんとの DM（D0CT0HS6SBF）を足した（改野「どんどん進めて返信も進めて」。GMOコイン専用ビューの切り替え完了の返信）。
- 2026-12-21: preferred に `#manage_jp0018-monami-shibuya`（C0ADWGGTGBV・澁谷さん）を足した（改野「送るところまで」。カフェのレジの打ち方の質問）。`dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-21: macbee に `#pj-gmoai自動化`（C0C5VURTMDL）を足した（改野「投稿して」。井上さんへの AIO 計測の返信）。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-22: macbee に二木さん（D0CPYH278RH・12/18 に足したはずが設定に無かった）・永井さん（D0CD0D0CCB0）・杉さん（D0BF99G9Z38）との DM を足した（改野「どんどん」。12/21 セキュリティ打合せのあとの連絡）。DM の ID は `conversations.open` で取った。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-27: preferred に `#ext_mirabo`（C0AAC316DE0）を足した（改野「許可して」。澤村さんへ火曜3名の授業時間の確認）。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。
- 2026-12-30: aiosoken に `#marketing`（C09K8LP89K8）を足した（改野「投稿もして」。鈴木さんへの microCMS の API キー作り直しの依頼）。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。投稿は齊藤さんが削除し、今後は #_founder でやり取りするので、同じ日に許可から外した。
- 2026-12-31: preferred に `#all_announcement`（C0481AANPLZ・全員参加）を足した（改野「おけ！」。全員への年末の挨拶・@here）。今回は改野に `/mcp` 再接続を頼んでしまった。次からは上の例のとおり `dist/src/index.js` を stdio で1回起動して呼び、改野の手を借りない。
- 2027-01-02: aiosoken に C0B38UDAB2B（AIO診断のアラートのチャンネル）を足した（改野「返信までしておいて」。診断の復旧の返信）。今回も `dist/src/index.js` を stdio で1回起動して呼んだ。
