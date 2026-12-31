#!/bin/bash
# MSI 機（Ubuntu）の初回起動で 1 回だけ流す。終わったら自分を無効にして再起動する（NVIDIA のドライバーを読むため）。
# ログ：/var/log/kaino-firstboot.log。途中で落ちたら、直して `sudo systemctl start kaino-firstboot` で流し直せる（各手順は二度流しても壊れない）。
set -euxo pipefail
exec >>/var/log/kaino-firstboot.log 2>&1
export DEBIAN_FRONTEND=noninteractive
U=$(getent passwd 1000 | cut -d: -f1)
H=$(getent passwd 1000 | cut -d: -f6)
SRC=/opt/kaino

# ネットを待つ（Wi-Fi は遅れて上がることがある）
for i in $(seq 1 60); do curl -fsS -m 5 https://archive.ubuntu.com >/dev/null && break; sleep 5; done

apt-get update
apt-get -y upgrade

# NVIDIA（RTX 4060 Laptop）。おすすめのドライバーを入れる
ubuntu-drivers install || ubuntu-drivers autoinstall

# Tailscale（ログインは Claude が LAN から ssh で `tailscale up` して行う。鍵は USB に入れない）
command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh
systemctl enable --now tailscaled

# Ollama：tailnet からだけ受ける（ufw で絞る）
command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
mkdir -p /etc/systemd/system/ollama.service.d
printf '[Service]\nEnvironment=OLLAMA_HOST=0.0.0.0:11434\n' >/etc/systemd/system/ollama.service.d/override.conf
systemctl daemon-reload
systemctl enable --now ollama
sleep 5
for m in qwen3:8b gemma3:4b qwen2.5vl:7b bge-m3; do ollama pull "$m" || true; done

# Whisper（faster-whisper・GPU）。ctranslate2 の対応に合わせて Python 3.12 を uv で用意する
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
sudo -u "$U" -H bash -c "
  set -e
  mkdir -p '$H/ai/jobs'
  [ -x '$H/ai/whisper/bin/python' ] || uv venv --python 3.12 '$H/ai/whisper'
  VIRTUAL_ENV='$H/ai/whisper' uv pip install faster-whisper nvidia-cublas-cu12 'nvidia-cudnn-cu12==9.*'
  cp '$SRC/transcribe.py' '$H/ai/whisper/transcribe.py'
"

# ファイアウォール：ssh は家の LAN と tailnet から、Ollama・mosh は tailnet からだけ
ufw default deny incoming
ufw default allow outgoing
ufw allow from 192.168.0.0/16 to any port 22 proto tcp
ufw allow from 100.64.0.0/10 to any port 22 proto tcp
ufw allow from 100.64.0.0/10 to any port 11434 proto tcp
ufw allow from 100.64.0.0/10 to any port 60000:61000 proto udp
ufw allow 5353/udp   # avahi（<host>.local で LAN から見つけられるように）
ufw --force enable

systemctl restart systemd-logind || true
systemctl disable kaino-firstboot.service
touch /var/lib/kaino-firstboot.done
reboot
