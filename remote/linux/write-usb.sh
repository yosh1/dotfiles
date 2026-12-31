#!/usr/bin/env bash
# build-iso.sh で作った ISO を USB メモリーに書く（Mac で実行）。
#
#   write-usb.sh            # 外付けのディスクを一覧するだけ
#   write-usb.sh disk4      # disk4 に書く（中身は消える）
#
# 内蔵ディスク・256GB を超えるディスクには書かない。書き込みには管理者の権限が要るので、
# macOS のパスワード入力の画面が出る（本人が入れる）。
set -euo pipefail
ISO="${ISO:-$HOME/.cache/kaino/linux/kaino-msi.iso}"
[ -f "$ISO" ] || { echo "ISO がありません。先に build-iso.sh"; exit 1; }

if [ $# -eq 0 ]; then diskutil list external physical; exit 0; fi
D="${1#/dev/}"
info=$(diskutil info "/dev/$D")
grep -qE 'Device Location: +External|Removable Media: +Removable' <<<"$info" || { echo "$D は外付けではありません。書きません"; exit 1; }
grep -qE 'Internal: +Yes' <<<"$info" && { echo "$D は内蔵です。書きません"; exit 1; }
bytes=$(awk -F'[()]' '/Disk Size/{print $2}' <<<"$info" | awk '{print $1}')
[ "${bytes:-0}" -gt 0 ] && [ "$bytes" -le 256000000000 ] || { echo "$D の大きさが想定外（$bytes バイト）。書きません"; exit 1; }
echo "書き込み先: /dev/$D  $(awk -F: '/Media Name/{gsub(/^ +/,"",$2); print $2}' <<<"$info")  $((bytes/1000000000))GB"

diskutil unmountDisk "/dev/$D"
osascript -e "do shell script \"dd if='$ISO' of=/dev/r$D bs=4m && sync\" with administrator privileges with prompt \"MSI 用の Linux を USB に書き込みます\""
diskutil eject "/dev/$D" || true
echo "書き込み完了。USB を MSI に差し、電源を入れてすぐ F11 を連打 → USB を選ぶ。あとは放っておけば入る（約 20〜40 分）。"
