# homecam — 家のカメラを Mac mini に録画する（クラウド料金なし）

Tapo C210 などの RTSP カメラの映像を、母艦の Mac mini に10分ごとのファイルで保存する。
**留守（away）のときだけ録画する。** 在宅かどうかは Home Assistant の `zone.home`（家にいる人数）で決める（`../homeassistant/`）。
HA に届かないときは `homecam home` / `away` で書いた値を使う。

```
カメラ ──RTSP(LAN)──▶ Mac mini: homecam run（LaunchAgent）──▶ ~/homecam/rec/YYYYMMDD-HHMMSS.mp4
iPhone の HA アプリ（位置情報）──▶ Home Assistant の zone.home ◀──2秒ごとに確認── homecam run
```

| ファイル | 役割 |
|---|---|
| `homecam` | 本体。`run`（録画ループ）・`home`/`away`・`status`・`snap`・`clean`・`install` |
| `env.example` | 設定の雛形。実物は `~/.config/homecam/env`（パスワードを含むので**リポに入れない**） |
| `com.yoshihisakaino.homecam.plist` | `install` が入れる LaunchAgent（ログイン時に起動・落ちたら再起動） |

## 動き
- 留守なら ffmpeg で録画する。映像は再エンコードせずにそのまま保存するので、CPU はほとんど使わない。
  - 音声は録らない。
  - 断片化 mp4 で書くので、途中で止まっても再生できる。
- `home` にすると2秒前後で録画が止まり、`away` に戻すと録画が再開する。
- カメラが落ちたら、30秒おきにつなぎ直す。
- 古い録画は10分ごとに消す。消す条件は次の3つのどれか。
  - 保存期間の `KEEP_DAYS` を過ぎた。
  - 録画の合計が `MAX_GB` を超えた。
  - ディスクの空きが `MIN_FREE_GB` を切った。
- 状態ファイル（`~/.config/homecam/state`）が無いときは away として扱い、録画する。

## セットアップ
1. **カメラ**
   - Tapo アプリでカメラを Wi-Fi につなぐ。
   - 設定 → 高度な設定 → **カメラアカウント** で RTSP 用のユーザー名とパスワードを作る。パスワードは英数字だけにする。
   - microSD も挿しておく。Mac mini が止まったときの控えになる。
   - Tapo Care（有料のクラウド録画）は契約しない。
2. **IP を固定する**：ルーターの DHCP でカメラの IP を固定する。
3. **Mac mini に入れる**：
   ```bash
   ~/Documents/github/dotfiles/remote/homecam/homecam install   # 1回目: ~/.config/homecam/env の雛形を作る
   vi ~/.config/homecam/env                                      # CAM_HOST・CAM_USER・CAM_PASS を書く
   homecam snap                                                  # ~/homecam/snapshot.jpg が撮れれば接続 OK
   homecam install                                               # 2回目: LaunchAgent を登録
   homecam status
   ```
4. **在宅の判定**：`~/.config/homecam/env` に `HA_URL` と `HA_TOKEN_FILE` を書く（`env.example` の末尾）。iPhone に Home Assistant の公式アプリを入れ、位置情報を「常に」にすると、家にいる人数が `zone.home` に出る。
   - HA を使わないなら、iPhone のショートカット（帰宅したとき／出発したとき）から ssh で `~/.local/bin/homecam home` / `away` を呼ぶ。SSH キーは Mac mini の `~/.ssh/authorized_keys` に手で足す。

## 録画を見る
- **Mac から**：`ssh mini` でログインして `ls ~/homecam/rec` で一覧を見る。手元に持ってくるなら `scp mini:homecam/rec/<ファイル名>.mp4 .`。
- **iPhone から**：Mac mini で次のコマンドを打つと、tailnet の中だけで一覧が見られる（未検証）。
  ```bash
  tailscale serve --bg --set-path /homecam ~/homecam/rec
  ```
  - 開く URL は `https://<mac-mini の MagicDNS 名>/homecam/`。
  - 見られなかったら、`python3 -m http.server` を `tailscale serve` の後ろに置く方法に切り替える。
  - funnel（インターネット公開）は使わない。
- **ライブで見る**：Tapo アプリを使う。

## 容量の目安
- `stream1`（高画質）は1日約20GB、`stream2`（360p）は1日約3GB。
- 2026-11 時点の Mac mini は空きが約30〜40GB しかないので、既定は `MAX_GB=25`・`MIN_FREE_GB=15`。
- 家事代行が来る時間帯だけ確認できれば足りる。長く残したい分は microSD 側に任せる。

## 確認済み（2026-11-30、Mac mini 上）
- テスト用の RTSP サーバー（mediamtx）とテスト映像を使って次を確かめた。
  - away で10秒ごとのファイルができる。
  - `home` から2秒で止まり、`away` で再開する。
  - 配信が止まったあと、つなぎ直す。
  - TERM を送ると ffmpeg も残さずに終わる。
  - `clean` で容量の上限どおりに古い順に消える。
- LaunchAgent から起動した ffmpeg が LAN の機器に届くことも確かめた。macOS 15 のローカルネットワークの権限では止められなかった。
- **実機のカメラではまだ試していない。** 試していないのは、Tapo の RTSP とショートカットの実際の切り替え。
