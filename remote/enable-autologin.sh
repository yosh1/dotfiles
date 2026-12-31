#!/usr/bin/env bash
# Mac を「再起動しても自動でログインして戻る」状態にする（Mac mini と同じ構成）。
#
#   enable-autologin.sh <ssh 先> <op:// のパスワード参照> [step]
#     step = status（既定・見るだけ）| disable-fv | autologin | reboot
#
# 手順は 2 段階。FileVault の暗号化解除は数時間かかり、終わるまで自動ログインは効かない。
#   1. disable-fv … FileVault を切る（裏で解除が進む）。pmset autorestart 1 も入れる
#   2. autologin  … 解除が終わったら autoLoginUser と /etc/kcpassword を書く
#   3. reboot     … 再起動して、戻ってくるかを確かめる
#
# パスワードは手元の op read → ssh の標準入力で渡す。画面・引数・ファイルには出さない
# （/etc/kcpassword は macOS が自動ログインに使う決まった形式。root だけが読める 600）。
# 代償：FileVault を切るので、盗まれると中身を読まれる（2026-12-31 改野が選択）。
set -euo pipefail

HOST="${1:?ssh 先}"; REF="${2:?op:// 参照}"; STEP="${3:-status}"

remote() {  # 1 行目にパスワードを流し、残りのスクリプトを実行する
  local b64; b64=$(printf '%s' "$1" | base64 | tr -d '\n')
  { op read "$REF"; printf '\n'; } | ssh -o ConnectTimeout=10 "$HOST" "bash -c \"\$(echo $b64 | base64 -D)\""
}

COMMON='set -euo pipefail
IFS= read -r PW
U=$(id -un)
sudo -k; printf "%s\n" "$PW" | sudo -S -p "" -v 2>/dev/null || { echo "sudo のパスワードが合いません"; exit 1; }
'

case "$STEP" in
status)
  ssh "$HOST" 'echo "user: $(id -un)"; fdesetup status; echo "autoLoginUser: $(defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser 2>/dev/null || echo なし)"; ls -l /etc/kcpassword 2>/dev/null || echo "kcpassword: なし"; pmset -g | grep -E "autorestart|womp"'
  ;;
disable-fv)
  remote "$COMMON"'
sudo pmset -a autorestart 1 2>/dev/null || true  # ノート型は対応しない
fdesetup status | grep -q "FileVault is Off" && { echo "FileVault はすでにオフ"; exit 0; }
PW="$PW" U="$U" /usr/bin/python3 -c "import os,plistlib,sys; sys.stdout.buffer.write(plistlib.dumps({\"Username\":os.environ[\"U\"],\"Password\":os.environ[\"PW\"]}))" \
  | sudo fdesetup disable -inputplist
fdesetup status'
  ;;
autologin)
  remote "$COMMON"'
fdesetup status | grep -q "FileVault is Off" || { fdesetup status; echo "まだ解除中。終わってから autologin を流す"; exit 2; }
# kcpassword: パスワードを決まった鍵で XOR し、12 バイト単位に埋めたもの
PW="$PW" /usr/bin/python3 -c "
import os,sys
k=bytes([0x7D,0x89,0x52,0x23,0xD2,0xBC,0xDD,0xEA,0xA3,0xB9,0x1F])
p=os.environ[\"PW\"].encode()+b\"\\0\"
p+=b\"\\0\"*((-len(p))%12)
sys.stdout.buffer.write(bytes(c^k[i%len(k)] for i,c in enumerate(p)))" \
  | sudo tee /etc/kcpassword >/dev/null
sudo chown root:wheel /etc/kcpassword; sudo chmod 600 /etc/kcpassword
sudo defaults write /Library/Preferences/com.apple.loginwindow autoLoginUser "$U"
echo "autoLoginUser: $(defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser)"'
  ;;
reboot)
  remote "$COMMON"'sudo shutdown -r +1 >/dev/null && echo "1 分後に再起動します"'
  ;;
*) echo "step は status|disable-fv|autologin|reboot"; exit 64 ;;
esac
