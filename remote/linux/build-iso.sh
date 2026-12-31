#!/usr/bin/env bash
# MSI 機用の「差して起動するだけで入る」Ubuntu Server の ISO を作る（Mac で実行）。
#
#   WIFI_SSID=Y WIFI_REF='op://Claude Agent/<項目>/password' build-iso.sh
#
# 出力：~/.cache/kaino/linux/kaino-msi.iso（中に Wi-Fi のパスワードが入るので 600。USB に書いたら消してよい）
# USB への書き込みは write-usb.sh。
set -euo pipefail
cd "$(dirname "$0")"

VER="${UBUNTU_VER:-26.04.1}"
SERIES="${VER%.*}"
[[ "$VER" == *.*.* ]] || SERIES="$VER"
ISO="ubuntu-$VER-live-server-amd64.iso"
HOSTNAME_="${MSI_HOSTNAME:-msi-linux}"
USERNAME_="${MSI_USER:-yosh1}"
PW_REF="${PW_REF:-op://Claude Agent/Linux ログイン（MSI）/password}"
KEYS_URL="${KEYS_URL:-https://github.com/yosh1.keys}"
: "${WIFI_SSID:?WIFI_SSID を入れる}"
[ -n "${STDIN_SECRETS:-}" ] || : "${WIFI_REF:?WIFI_REF（op:// 参照）を入れる}"

CACHE="$HOME/.cache/kaino/linux"; mkdir -p "$CACHE"; chmod 700 "$CACHE"
command -v xorriso >/dev/null || brew install xorriso

# 1. ISO を落としてハッシュを確かめる
if [ ! -f "$CACHE/$ISO" ]; then
  curl -fL --progress-bar -o "$CACHE/$ISO.part" "https://releases.ubuntu.com/$SERIES/$ISO"
  mv "$CACHE/$ISO.part" "$CACHE/$ISO"
fi
want=$(curl -fsS "https://releases.ubuntu.com/$SERIES/SHA256SUMS" | awk -v f="*$ISO" '$2==f{print $1}')
got=$(shasum -a 256 "$CACHE/$ISO" | cut -d' ' -f1)
[ -n "$want" ] && [ "$want" = "$got" ] || { echo "ISO のハッシュが合いません（$got / $want）"; rm -f "$CACHE/$ISO"; exit 1; }
echo "ISO OK: $ISO"

# 2. 雛形を埋める（値は環境変数で python に渡し、引数・画面には出さない）
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT; chmod 700 "$WORK"
mkdir -p "$WORK/kaino"
cp kaino/firstboot.sh kaino/kaino-firstboot.service "$WORK/kaino/"
cp ../windows/transcribe.py "$WORK/kaino/"
KEYS=$(curl -fsS "$KEYS_URL"); [ -n "$KEYS" ] || { echo "公開鍵が取れません"; exit 1; }
# 別の Mac で作るときは、値を標準入力で渡せる：{ op read PW; op read WIFI; } | ssh mini 'STDIN_SECRETS=1 ... build-iso.sh'
if [ -n "${STDIN_SECRETS:-}" ]; then IFS= read -r PW_PLAIN; IFS= read -r WIFI_PSK; else
  PW_PLAIN=$(op read "$PW_REF"); WIFI_PSK=$(op read "$WIFI_REF"); fi
[ -n "$PW_PLAIN" ] && [ ${#WIFI_PSK} -ge 8 ] || { echo "パスワードか Wi-Fi のパスワードが空・短すぎます（1Password から読めていない）"; exit 1; }
PWHASH=$(printf '%s' "$PW_PLAIN" | tr -d '\n' | openssl passwd -6 -stdin); unset PW_PLAIN
WIFI_PSK=$(printf '%s' "$WIFI_PSK" | tr -d '\n')
export KEYS PWHASH WIFI_PSK WIFI_SSID HOSTNAME_ USERNAME_
python3 - autoinstall.yaml.tmpl "$WORK/autoinstall.yaml" <<'PY'
import os, sys, json
s = open(sys.argv[1], encoding="utf-8").read()
keys = "\n".join("      - " + json.dumps(k.strip()) for k in os.environ["KEYS"].splitlines() if k.strip())
for k, v in {"@SSH_KEYS@": keys, "@PWHASH@": os.environ["PWHASH"], "@HOSTNAME@": os.environ["HOSTNAME_"],
             "@USERNAME@": os.environ["USERNAME_"],
             "@WIFI_SSID@": os.environ["WIFI_SSID"].replace("\\", "\\\\").replace('"', '\\"'),
             "@WIFI_PSK@": os.environ["WIFI_PSK"].replace("\\", "\\\\").replace('"', '\\"')}.items():
    s = s.replace(k, v)
open(sys.argv[2], "w", encoding="utf-8").write(s)
PY
unset PWHASH WIFI_PSK
grep -q '@[A-Z_]*@' "$WORK/autoinstall.yaml" && { echo "埋め残しがあります"; exit 1; }
python3 -c 'import sys,yaml; yaml.safe_load(open(sys.argv[1]))' "$WORK/autoinstall.yaml" 2>/dev/null \
  || ruby -ryaml -e 'YAML.load_file(ARGV[0])' "$WORK/autoinstall.yaml"

# 3. GRUB に autoinstall を足して、確認なしで始まるようにする
xorriso -osirrox on -indev "$CACHE/$ISO" -extract /boot/grub/grub.cfg "$WORK/grub.cfg" 2>/dev/null
chmod u+w "$WORK/grub.cfg"
sed -i '' -E 's#(linux[[:space:]]+/casper/vmlinuz)[[:space:]]+---#\1 autoinstall ---#; s/^set timeout=.*/set timeout=5/' "$WORK/grub.cfg"
grep -q 'vmlinuz autoinstall' "$WORK/grub.cfg" || { echo "grub.cfg に autoinstall を入れられません"; exit 1; }

# 4. ISO に詰め直す（起動の仕組みは元の ISO のまま）
OUT="$CACHE/kaino-msi.iso"; rm -f "$OUT"
xorriso -indev "$CACHE/$ISO" -outdev "$OUT" \
  -map "$WORK/autoinstall.yaml" /autoinstall.yaml \
  -map "$WORK/grub.cfg" /boot/grub/grub.cfg \
  -map "$WORK/kaino" /kaino \
  -boot_image any replay 2>&1 | grep -iE 'error|sorry|written' || true
chmod 600 "$OUT"
ls -lh "$OUT"
