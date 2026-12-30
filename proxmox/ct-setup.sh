#!/usr/bin/env bash
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive

apt-get update
apt-get install -y --no-install-recommends \
  python3 \
  python3-venv \
  python3-pip \
  ca-certificates

python3 -m venv /opt/nextcloud-mcp/venv
/opt/nextcloud-mcp/venv/bin/pip install --upgrade pip
/opt/nextcloud-mcp/venv/bin/pip install /opt/nextcloud-mcp

if ! id -u nextcloud-mcp >/dev/null 2>&1; then
  useradd --system \
    --home-dir /opt/nextcloud-mcp \
    --shell /usr/sbin/nologin \
    nextcloud-mcp
fi

cat > /etc/systemd/system/nextcloud-mcp.service <<'EOF'
[Unit]
Description=Nextcloud MCP Server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=nextcloud-mcp
Group=nextcloud-mcp
WorkingDirectory=/opt/nextcloud-mcp
EnvironmentFile=/etc/nextcloud-mcp.env
ExecStart=/opt/nextcloud-mcp/venv/bin/nextcloud-mcp
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ProtectSystem=full

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now nextcloud-mcp.service
