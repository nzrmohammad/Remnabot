#!/usr/bin/env bash
# Remnabot - Persistent Same-Server Hairpin NAT Fix (Host/Xray -> Local Docker Nginx)
#
# Solves TCP Connection Timeout when a co-hosted Xray node (network_mode: host) or
# local process connects to the VPS's own public IPv4 on ports 80/443 while Nginx
# runs inside a Docker bridge container (0.0.0.0:80/443 -> docker-proxy).
#
# Usage:
#   sudo bash scripts/setup_hairpin_fix.sh                 # Auto-detect server IPv4
#   sudo bash scripts/setup_hairpin_fix.sh --ip 1.2.3.4    # Specify IPv4 explicitly
#   sudo bash scripts/setup_hairpin_fix.sh --uninstall     # Cleanly revert everything

set -euo pipefail

SERVICE_NAME="remna-hairpin-fix.service"
SERVICE_PATH="/etc/systemd/system/${SERVICE_NAME}"
SYSCTL_PATH="/etc/sysctl.d/99-remna-loopback.conf"
PUBLIC_IP=""
PORTS="80,443"
ACTION="install"

usage() {
  cat <<'EOF'
Usage:
  sudo bash scripts/setup_hairpin_fix.sh [--ip <PUBLIC_IPV4>] [--ports 80,443]
  sudo bash scripts/setup_hairpin_fix.sh --uninstall
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --ip)
      PUBLIC_IP="${2:-}"
      shift 2
      ;;
    --ports)
      PORTS="${2:-}"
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

if [[ "${ACTION}" == "uninstall" ]]; then
  echo "Removing ${SERVICE_NAME} and loopback sysctl override..."
  if systemctl list-unit-files "${SERVICE_NAME}" >/dev/null 2>&1; then
    systemctl disable --now "${SERVICE_NAME}" || true
  fi
  rm -f "${SERVICE_PATH}" "${SYSCTL_PATH}"
  systemctl daemon-reload
  sysctl --system >/dev/null 2>&1 || true
  echo "Done. Hairpin NAT workaround has been removed."
  exit 0
fi

if [[ -z "${PUBLIC_IP}" ]]; then
  if ! PUBLIC_IP="$(detect_public_ipv4)"; then
    echo "Error: Could not auto-detect server IPv4. Pass it explicitly with --ip <IPV4>." >&2
    exit 1
  fi
fi

if ! is_valid_ipv4 "${PUBLIC_IP}"; then
  echo "Error: Invalid IPv4 address: ${PUBLIC_IP}" >&2
  exit 1
fi

if ! [[ "${PORTS}" =~ ^[0-9]+(,[0-9]+)*$ ]]; then
  echo "Error: Invalid ports list: ${PORTS} (example: 80,443)" >&2
  exit 1
fi

echo "Configuring persistent Hairpin NAT fix for ${PUBLIC_IP} (TCP ports: ${PORTS})..."

printf 'net.ipv4.conf.all.route_localnet = 1\n' > "${SYSCTL_PATH}"
sysctl -w net.ipv4.conf.all.route_localnet=1 >/dev/null

cat <<EOF > "${SERVICE_PATH}"
[Unit]
Description=Remnabot Host/Xray Hairpin NAT Fix for Local Docker Nginx (${PUBLIC_IP})
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'iptables -t nat -C OUTPUT -d ${PUBLIC_IP}/32 -p tcp -m multiport --dports ${PORTS} -j DNAT --to-destination 127.0.0.1 2>/dev/null || iptables -t nat -I OUTPUT 1 -d ${PUBLIC_IP}/32 -p tcp -m multiport --dports ${PORTS} -j DNAT --to-destination 127.0.0.1'
ExecStop=/bin/sh -c 'iptables -t nat -D OUTPUT -d ${PUBLIC_IP}/32 -p tcp -m multiport --dports ${PORTS} -j DNAT --to-destination 127.0.0.1 2>/dev/null || true'

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now "${SERVICE_NAME}"
systemctl status "${SERVICE_NAME}" --no-pager -l || true

echo "Success! Verify with: curl -4 -I --max-time 5 https://<your-webapp-domain>/health"
