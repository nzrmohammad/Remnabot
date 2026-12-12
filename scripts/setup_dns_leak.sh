#!/usr/bin/env bash
# Remnabot - Isolated Authoritative DNS Leak Responder Installer (systemd)
#
# Installs scripts/dns_leak_responder.py into /opt/remna-dns-leak/ (isolated from
# the bot's .env and secrets) and runs it under unprivileged `nobody` bound strictly
# to the VPS public IPv4 on port 53 (zero conflict with systemd-resolved on 127.0.0.53).
#
# Usage:
#   sudo bash scripts/setup_dns_leak.sh --domain leak.yourdomain.com
#   sudo bash scripts/setup_dns_leak.sh --domain leak.yourdomain.com --ip 1.2.3.4 --http-host 172.17.0.1
#   sudo bash scripts/setup_dns_leak.sh --uninstall

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_PY="${SCRIPT_DIR}/dns_leak_responder.py"
INSTALL_DIR="/opt/remna-dns-leak"
INSTALLED_PY="${INSTALL_DIR}/dns_leak_responder.py"
SERVICE_NAME="remna-dns-leak.service"
SERVICE_PATH="/etc/systemd/system/${SERVICE_NAME}"

LEAK_DOMAIN=""
PUBLIC_IP=""
HTTP_HOST=""
HTTP_PORT="8053"
DNS_PORT="53"
ACTION="install"

usage() {
  cat <<'EOF'
Usage:
  sudo bash scripts/setup_dns_leak.sh --domain <leak.yourdomain.com> [--ip <PUBLIC_IPV4>] [--http-host <172.17.0.1|127.0.0.1>] [--http-port 8053] [--dns-port 53]
  sudo bash scripts/setup_dns_leak.sh --uninstall
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --domain)
      LEAK_DOMAIN="${2:-}"
      shift 2
      ;;
    --ip)
      PUBLIC_IP="${2:-}"
      shift 2
      ;;
    --http-host)
      HTTP_HOST="${2:-}"
      shift 2
      ;;
    --http-port)
      HTTP_PORT="${2:-}"
      shift 2
      ;;
    --dns-port)
      DNS_PORT="${2:-}"
      shift 2
      ;;
    --uninstall)
      ACTION="uninstall"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ "${EUID}" -ne 0 ]]; then
  echo "Error: Please run this script with sudo / root privileges." >&2
  exit 1
fi

is_valid_ipv4() {
  local ip="$1"
  [[ "${ip}" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || return 1
  local IFS='.'
  read -r a b c d <<< "${ip}"
  (( a <= 255 && b <= 255 && c <= 255 && d <= 255 ))
}

is_valid_port() {
  local p="$1"
  [[ "${p}" =~ ^[0-9]+$ ]] && (( p >= 1 && p <= 65535 ))
}

detect_public_ipv4() {
  local ip=""
  ip="$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src") {print $(i+1); exit}}')"
  if is_valid_ipv4 "${ip}"; then
    echo "${ip}"
    return 0
  fi
  if command -v curl >/dev/null 2>&1; then
    ip="$(curl -4 -fsS --max-time 4 https://ifconfig.me 2>/dev/null | tr -d '[:space:]')"
    if is_valid_ipv4 "${ip}"; then
      echo "${ip}"
      return 0
    fi
  fi
  return 1
}

detect_http_host() {
  local gw=""
  if command -v docker >/dev/null 2>&1; then
    gw="$(docker exec remnawave-bot getent hosts host.docker.internal 2>/dev/null | awk '{print $1; exit}' || true)"
    if is_valid_ipv4 "${gw}"; then
      echo "${gw}"
      return 0
    fi
    gw="$(ip -4 -o addr show dev docker0 2>/dev/null | awk '{split($4,a,"/"); print a[1]; exit}' || true)"
    if is_valid_ipv4 "${gw}"; then
      echo "${gw}"
      return 0
    fi
  fi
  echo "127.0.0.1"
}

if [[ "${ACTION}" == "uninstall" ]]; then
  echo "Removing ${SERVICE_NAME} and ${INSTALL_DIR}..."
  if systemctl list-unit-files "${SERVICE_NAME}" >/dev/null 2>&1; then
    systemctl disable --now "${SERVICE_NAME}" || true
  fi
  rm -f "${SERVICE_PATH}"
  rm -rf "${INSTALL_DIR}"
  systemctl daemon-reload
  echo "Done. Isolated DNS leak responder has been removed."
  exit 0
fi

if [[ ! -f "${SOURCE_PY}" ]]; then
  echo "Error: Source script not found at ${SOURCE_PY}" >&2
  exit 1
fi

LEAK_DOMAIN="$(echo "${LEAK_DOMAIN}" | tr '[:upper:]' '[:lower:]' | sed 's/^\*\.//; s/\.$//')"
if [[ -z "${LEAK_DOMAIN}" ]] || ! [[ "${LEAK_DOMAIN}" =~ ^[a-z0-9]([a-z0-9.-]{1,120}[a-z0-9])$ ]]; then
  echo "Error: Valid --domain is required (example: --domain leak.yourdomain.com)." >&2
  usage >&2
  exit 1
fi

if [[ -z "${PUBLIC_IP}" ]]; then
  if ! PUBLIC_IP="$(detect_public_ipv4)"; then
    echo "Error: Could not auto-detect server IPv4. Pass it explicitly with --ip <IPV4>." >&2
    exit 1
  fi
fi

if ! is_valid_ipv4 "${PUBLIC_IP}"; then
  echo "Error: Invalid --ip address: ${PUBLIC_IP}" >&2
  exit 1
fi

if [[ -z "${HTTP_HOST}" ]]; then
  HTTP_HOST="$(detect_http_host)"
fi

if ! is_valid_ipv4 "${HTTP_HOST}"; then
  echo "Error: Invalid --http-host address: ${HTTP_HOST}" >&2
  exit 1
fi

if ! is_valid_port "${DNS_PORT}" || ! is_valid_port "${HTTP_PORT}"; then
  echo "Error: Invalid port number (DNS=${DNS_PORT}, HTTP=${HTTP_PORT})." >&2
  exit 1
fi

echo "Installing isolated DNS leak responder..."
echo "  Domain    : ${LEAK_DOMAIN}"
echo "  DNS Bind  : ${PUBLIC_IP}:${DNS_PORT} (UDP/TCP)"
echo "  HTTP Bind : ${HTTP_HOST}:${HTTP_PORT} (internal only)"

mkdir -p "${INSTALL_DIR}"
cp "${SOURCE_PY}" "${INSTALLED_PY}"
chmod 644 "${INSTALLED_PY}"

AFTER_UNITS="network-online.target"
if systemctl list-unit-files docker.service >/dev/null 2>&1; then
  AFTER_UNITS="${AFTER_UNITS} docker.service"
fi

cat <<EOF > "${SERVICE_PATH}"
[Unit]
Description=Remnabot Isolated DNS Leak Responder (${LEAK_DOMAIN})
After=${AFTER_UNITS}
Wants=network-online.target

[Service]
Type=simple
User=nobody
Group=nogroup
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
Environment=DNS_LEAK_BIND_IP=${PUBLIC_IP}
Environment=DNS_LEAK_PORT=${DNS_PORT}
Environment=DNS_LEAK_HTTP_HOST=${HTTP_HOST}
Environment=DNS_LEAK_HTTP_PORT=${HTTP_PORT}
Environment=DNS_LEAK_DOMAIN=${LEAK_DOMAIN}
ExecStart=/usr/bin/python3 ${INSTALLED_PY}
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now "${SERVICE_NAME}"
systemctl status "${SERVICE_NAME}" --no-pager -l || true

BOT_LOCAL_URL="http://127.0.0.1:${HTTP_PORT}"
if [[ "${HTTP_HOST}" != "127.0.0.1" ]]; then
  BOT_LOCAL_URL="http://host.docker.internal:${HTTP_PORT}"
fi

cat <<EOF

Next steps:
1. Ensure Cloudflare DNS has:
   - A  record: ns-leak.<root-domain> -> ${PUBLIC_IP} (DNS Only / Gray Cloud)
   - NS record: ${LEAK_DOMAIN} -> ns-leak.<root-domain>
2. Add these lines to your bot .env and restart the bot container:
   DNS_LEAK_DOMAIN=${LEAK_DOMAIN}
   DNS_LEAK_LOCAL_URL=${BOT_LOCAL_URL}
EOF
