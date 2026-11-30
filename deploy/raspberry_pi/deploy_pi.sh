#!/usr/bin/env bash
set -euo pipefail

# MarketIQ Raspberry Pi Zero 2 W Deployment Helper Script
# Run on the Raspberry Pi ONLY when ready for the Pi deployment phase.

INSTALL_DIR="${1:-/opt/marketiq}"

echo "==> Preparing MarketIQ in ${INSTALL_DIR}"
sudo mkdir -p "${INSTALL_DIR}"
sudo chown -R "$USER:$USER" "${INSTALL_DIR}"

echo "==> Creating Python virtual environment"
python3 -m venv "${INSTALL_DIR}/.venv"
"${INSTALL_DIR}/.venv/bin/pip" install --upgrade pip
"${INSTALL_DIR}/.venv/bin/pip" install --no-cache-dir -r "${INSTALL_DIR}/deploy/raspberry_pi/requirements-pi.txt"

if [ ! -f "${INSTALL_DIR}/backend/.env" ]; then
  cp "${INSTALL_DIR}/.env.example" "${INSTALL_DIR}/backend/.env"
  echo "==> Created ${INSTALL_DIR}/backend/.env (edit with your API keys or leave blank for DEMO MODE)"
fi

echo "==> Verifying pre-built frontend dist/ exists"
if [ ! -d "${INSTALL_DIR}/frontend/rankenberry-frontent/dist" ]; then
  echo "WARNING: Pre-built frontend dist/ not found. Build on your dev machine with 'npm run build' and copy dist/ to avoid building Node.js on 512MB Pi RAM."
fi

echo "==> Installing systemd unit"
sudo cp "${INSTALL_DIR}/deploy/raspberry_pi/marketiq.service" /etc/systemd/system/marketiq.service
sudo systemctl daemon-reload
sudo systemctl enable marketiq.service
sudo systemctl restart marketiq.service
sudo systemctl status marketiq.service --no-pager
