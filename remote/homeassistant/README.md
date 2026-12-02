# homeassistant — 家の操作を Mac mini の Home Assistant にまとめ、Claude から MCP で動かす

```
iPhone の Claude アプリ ─Remote Control─▶ Mac mini の Claude Code（me/）─MCP─▶ Home Assistant ─▶ 家電・スマホ・カメラ
```

- Home Assistant は OrbStack のコンテナで動かす（`compose.yaml`）。画面は `http://localhost:8123`、出先からは tailnet で `http://<mac-mini>:8123`。
- 設定とデータは `~/homeassistant/config`（リポの外）。

## 起動・更新
```bash
cd ~/Documents/github/dotfiles/remote/homeassistant
docker compose up -d                 # 起動
docker compose pull && docker compose up -d   # 更新
docker logs -f homeassistant         # ログ
```
- **OrbStack をログイン時に起動しておくこと**（`orb config set app.start_at_login true`、または OrbStack の設定）。止まっていると HA も上がらない。

## Claude とのつなぎ方
- HA の **Model Context Protocol Server** 連携を入れてある（設定 → デバイスとサービス）。エンドポイントは `http://localhost:8123/api/mcp`。
- Claude Code には **`me/` だけ**に登録した（local スコープ。会社のディレクトリからは見えない）：
  ```bash
  cd ~/Documents/github/me
  claude mcp add --transport http -s local home-assistant http://localhost:8123/api/mcp \
    --header "Authorization: Bearer $(cat ~/homeassistant/.llat)"
  ```
- MCP は「All LLM APIs」で作られ、`call_action` も出ている。**公開設定だけで操作を制限できるとは考えない。** 鍵をつなぐ前に Assist だけに絞り、動作を確かめる。

## 秘密情報の置き場所（リポには入れない）
| もの | 場所 |
|---|---|
| オーナー（`yosh1`）のパスワード | macOS キーチェーン `homeassistant-owner`（`security find-generic-password -s homeassistant-owner -w`） |
| 長期アクセストークン（Claude Code・homecam 用） | `~/homeassistant/.llat`（600）。HA のプロフィール → セキュリティから無効にできる |

## つなぐもの（順番）
1. **iPhone・余ったスマホに HA の公式アプリ**を入れる → 在宅の判定（`zone.home`）。`homecam` の録画がこれで自動で切り替わる。
2. **余ったスマホを壁のパネル**にする（HA アプリを常時表示）。Android なら IP Webcam でカメラにもなる。
3. 赤外線リモコン（エアコン・照明・テレビ）：SwitchBot ハブ2 か Nature Remo を、メーカーのクラウド経由で連携する。
4. Tapo のカメラ：HA の Tapo 連携でライブ表示。録画は `../homecam/` のまま。

## Mac mini で動かす制約
- コンテナから Mac の **Bluetooth は使えない**。**Matter**（IPv6 マルチキャスト）も不安定。最初はクラウド連携の機器で組む。
- Bluetooth・Matter の機器を増やすときは、HA を小型 PC（N100 など）の Home Assistant OS に移す。設定はバックアップから戻せる。
