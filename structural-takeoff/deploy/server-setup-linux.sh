#!/usr/bin/env bash
# Office AI server (Linux). Run with sudo AFTER installing Ollama (official install script / package).
# Usage: sudo ./server-setup-linux.sh [qwen2.5:7b]
set -euo pipefail
MODEL="${1:-qwen2.5:7b}"
command -v ollama >/dev/null || { echo "Install Ollama first." >&2; exit 1; }

# Listen on the office network (default is localhost only)
mkdir -p /etc/systemd/system/ollama.service.d
printf '[Service]\nEnvironment="OLLAMA_HOST=0.0.0.0"\n' > /etc/systemd/system/ollama.service.d/office.conf
systemctl daemon-reload
systemctl restart ollama

# Port 11434 open to private (office) networks only
if command -v ufw >/dev/null; then
  for net in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16; do ufw allow from "$net" to any port 11434 proto tcp; done
  ufw deny 11434/tcp
fi

ollama pull "$MODEL"
echo "Done. On each engineer's machine run: client-setup.bat $(hostname -I | awk '{print $1}')"
