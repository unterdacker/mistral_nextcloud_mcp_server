#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "Bitte als root auf dem Proxmox-VE-Host ausführen." >&2
  exit 1
fi

for required_command in pct pvesh tar curl; do
  if ! command -v "${required_command}" >/dev/null 2>&1; then
    echo "Benötigter Befehl nicht gefunden: ${required_command}" >&2
    exit 1
  fi
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [[ -n "${SCRIPT_DIR}" && -f "${SCRIPT_DIR}/../pyproject.toml" && -f "${SCRIPT_DIR}/../proxmox/ct-setup.sh" ]]; then
  REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
else
  REPO_ROOT=""
fi
PROJECT_ARCHIVE_URL="${PROJECT_ARCHIVE_URL:-https://github.com/unterdacker/mistral_nextcloud_mcp_server/archive/refs/heads/main.tar.gz}"

NODE="${NODE:-$(hostname -s)}"
STORAGE="${STORAGE:-local-lvm}"
TEMPLATE_STORAGE="${TEMPLATE_STORAGE:-local}"
CORES="${var_cpu:-${CORES:-2}}"
RAM="${var_ram:-${RAM:-2048}}"
DISK="${var_disk:-${DISK:-8}}"
UNPRIVILEGED="${UNPRIVILEGED:-1}"
CT_HOSTNAME="${CT_HOSTNAME:-nextcloud-mcp}"
NET0="${NET0:-name=eth0,bridge=vmbr0,ip=dhcp}"
MCP_HOST="${MCP_HOST:-0.0.0.0}"
MCP_PORT="${MCP_PORT:-8000}"

if [[ -z "${CT_ID:-}" ]]; then
  CT_ID="$(pvesh get /cluster/nextid --output-json | tr -d '[:space:]"')"
fi
if [[ ! "${CT_ID}" =~ ^[0-9]+$ ]]; then
  echo "Ungültige CT-ID: ${CT_ID}" >&2
  exit 1
fi

if [[ -z "${CT_TEMPLATE:-}" ]]; then
  CT_TEMPLATE="$(
    pvesh get "/nodes/${NODE}/storage/${TEMPLATE_STORAGE}/content" --output-json |
      grep -oE '"volid"[[:space:]]*:[[:space:]]*"[^"]*debian-12-standard[^"]*"' |
      head -n 1 |
      sed -E 's/.*"volid"[[:space:]]*:[[:space:]]*"([^"]*)".*/\1/' || true
  )"
fi
if [[ -z "${CT_TEMPLATE}" ]]; then
  echo "Kein Debian-12-Template gefunden. Setze CT_TEMPLATE auf eine Template-Volume-ID." >&2
  exit 1
fi

if [[ -z "${NEXTCLOUD_WEBDAV_URL:-}" ]]; then
  read -r -p "Nextcloud-WebDAV-URL (HTTPS): " NEXTCLOUD_WEBDAV_URL
fi
if [[ "${NEXTCLOUD_WEBDAV_URL}" != https://* ]]; then
  echo "NEXTCLOUD_WEBDAV_URL muss HTTPS verwenden." >&2
  exit 1
fi
if [[ -z "${NEXTCLOUD_USERNAME:-}" ]]; then
  read -r -p "Nextcloud-Benutzername: " NEXTCLOUD_USERNAME
fi
if [[ -z "${NEXTCLOUD_APP_PASSWORD:-}" ]]; then
  read -r -s -p "Nextcloud-App-Passwort: " NEXTCLOUD_APP_PASSWORD
  echo
fi
if [[ -z "${NEXTCLOUD_USERNAME}" || -z "${NEXTCLOUD_APP_PASSWORD}" ]]; then
  echo "Nextcloud-Benutzername und App-Passwort sind erforderlich." >&2
  exit 1
fi

if [[ -z "${MCP_AUTH_TOKEN:-}" ]]; then
  MCP_AUTH_TOKEN="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
fi

if [[ "${ASSUME_YES:-0}" != "1" ]]; then
  read -r -p "LXC ${CT_ID} auf ${NODE} mit ${CORES} CPU, ${RAM} MB RAM und ${DISK} GB Disk erstellen? [j/N] " answer
  if [[ ! "${answer}" =~ ^[yYjJ] ]]; then
    echo "Installation abgebrochen."
    exit 1
  fi
fi

if ! pct status "${CT_ID}" >/dev/null 2>&1; then
  echo "LXC ${CT_ID} wird erstellt..."
  pct create "${CT_ID}" "${CT_TEMPLATE}" \
    --hostname "${CT_HOSTNAME}" \
    --cores "${CORES}" \
    --memory "${RAM}" \
    --storage "${STORAGE}" \
    --rootfs "${STORAGE}:${DISK}" \
    --unprivileged "${UNPRIVILEGED}" \
    --net0 "${NET0}" \
    --onboot 1
fi
pct start "${CT_ID}" >/dev/null 2>&1 || true

for _ in {1..30}; do
  if pct exec "${CT_ID}" -- true >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
if ! pct exec "${CT_ID}" -- true >/dev/null 2>&1; then
  echo "LXC ${CT_ID} wurde nicht erreichbar." >&2
  exit 1
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

if [[ -n "${REPO_ROOT}" ]]; then
  tar -C "${REPO_ROOT}" \
    --exclude=.git \
    --exclude=.venv \
    --exclude=__pycache__ \
    --exclude=.pytest_cache \
    -czf "${TMP_DIR}/project.tar.gz" .
else
  echo "Projektarchiv von GitHub wird geladen..."
  curl -fsSL "${PROJECT_ARCHIVE_URL}" -o "${TMP_DIR}/github-project.tar.gz"
  mkdir -p "${TMP_DIR}/project"
  tar -xzf "${TMP_DIR}/github-project.tar.gz" -C "${TMP_DIR}/project" --strip-components=1
  tar -C "${TMP_DIR}/project" -czf "${TMP_DIR}/project.tar.gz" .
fi

cat > "${TMP_DIR}/nextcloud-mcp.env" <<EOF
NEXTCLOUD_WEBDAV_URL=${NEXTCLOUD_WEBDAV_URL}
NEXTCLOUD_USERNAME=${NEXTCLOUD_USERNAME}
NEXTCLOUD_APP_PASSWORD=${NEXTCLOUD_APP_PASSWORD}
NEXTCLOUD_REQUEST_TIMEOUT=30
MCP_TRANSPORT=streamable-http
MCP_HOST=${MCP_HOST}
MCP_PORT=${MCP_PORT}
MCP_AUTH_TOKEN=${MCP_AUTH_TOKEN}
LOG_LEVEL=INFO
EOF
chmod 600 "${TMP_DIR}/nextcloud-mcp.env"

echo "Projekt wird in LXC ${CT_ID} kopiert..."
pct push "${CT_ID}" "${TMP_DIR}/project.tar.gz" /tmp/nextcloud-mcp-project.tar.gz
pct push "${CT_ID}" "${TMP_DIR}/nextcloud-mcp.env" /tmp/nextcloud-mcp.env
pct exec "${CT_ID}" -- mkdir -p /opt/nextcloud-mcp
pct exec "${CT_ID}" -- tar -xzf /tmp/nextcloud-mcp-project.tar.gz -C /opt/nextcloud-mcp
pct exec "${CT_ID}" -- install -m 600 /tmp/nextcloud-mcp.env /etc/nextcloud-mcp.env
pct exec "${CT_ID}" -- rm -f /tmp/nextcloud-mcp-project.tar.gz /tmp/nextcloud-mcp.env

echo "MCP-Dienst wird installiert und gestartet..."
pct exec "${CT_ID}" -- bash /opt/nextcloud-mcp/proxmox/ct-setup.sh

CT_IP="$(pct exec "${CT_ID}" -- hostname -I | awk '{print $1}')"
echo
echo "Installation abgeschlossen."
echo "LXC-ID: ${CT_ID}"
echo "MCP-Endpunkt: http://${CT_IP:-<CT-IP>}:${MCP_PORT}/mcp"
echo "Zugangsdaten und Bearer-Token: /etc/nextcloud-mcp.env im LXC"
echo "Es wurden kein Port-Forwarding und keine öffentlichen Firewall-Regeln angelegt."
