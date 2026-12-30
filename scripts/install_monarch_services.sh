#!/usr/bin/env bash
# ==============================================================================
# Project Monarch - Systemd Service Unit Installation & Deployment Script
# Configures auto-restarting systemd unit files for:
#   1. solenoid-splice-listener.service (Level 0 Hardware Kill-Switch; source: osgood-rupert-box/scripts/solenoid_splice_listener.py)
#   2. alp-worker-daemon.service        (Track 00: ALP Memory Bus & Context Lookup)
#   3. hce-worker-daemon.service        (Track 01: HCE Thermal & RAM Monitor)
#   4. shem-worker-daemon.service       (Track 02: Shem Regex Soldering & Accessibility)
#   5. shaun-worker-daemon.service      (Track 03: Shaun Local LLM & OpenSCAD CAD)
# ==============================================================================

set -euo pipefail

INSTALL_DIR="/opt/monarch/daemons"
SERVICE_DIR="/etc/systemd/system"
MONARCH_USER="monarch"

echo "=== Initializing Project Monarch Systemd Setup ==="

if ! id "$MONARCH_USER" &>/dev/null; then
    echo "[+] Creating system user $MONARCH_USER..."
    sudo useradd -r -s /usr/sbin/nologin -G gpio,dialout "$MONARCH_USER" || true
fi

sudo mkdir -p "$INSTALL_DIR"
sudo mkdir -p /var/log/monarch

cat <<'EOF' | sudo tee "$SERVICE_DIR/solenoid-splice-listener.service" > /dev/null
[Unit]
Description=Project Monarch Solenoid Splice Listener Daemon (Level 0 Hardware Kill-Switch)
After=network.target
Wants=network-online.target

[Service]
Type=simple
User=root
Group=root
WorkingDirectory=/opt/monarch/daemons
ExecStart=/usr/bin/python3 /opt/monarch/daemons/solenoid_splice_listener.py
Restart=always
RestartSec=2s
Environment=PYTHONUNBUFFERED=1
Environment=PUB_SUB_URL=tcp://127.0.0.1:5555
Environment=RELAY_GPIO_PIN=17
ProtectSystem=full
ProtectHome=true
NoNewPrivileges=false
StandardOutput=journal
StandardError=journal
SyslogIdentifier=solenoid-splice

[Install]
WantedBy=multi-user.target
EOF

install_worker_unit() {
    local track="$1"
    local desc="$2"
    local script="$3"
    local extra_env="${4:-}"
    local extra_limits="${5:-}"

    cat <<EOF | sudo tee "$SERVICE_DIR/${track}-worker-daemon.service" > /dev/null
[Unit]
Description=${desc}
After=network.target postgresql.service
Wants=postgresql.service

[Service]
Type=simple
User=monarch
Group=monarch
WorkingDirectory=/opt/monarch/daemons
ExecStart=/usr/bin/python3 /opt/monarch/daemons/${script}
Restart=always
RestartSec=5s
Environment=PYTHONUNBUFFERED=1
EnvironmentFile=/etc/monarch/monarch.env
Environment=WORKER_ID=${track}-worker-node-01
Environment=PGMQ_QUEUE=pgmq_track_${track}
Environment=VISIBILITY_TIMEOUT_SEC=300
Environment=POLL_INTERVAL_SEC=1.0
${extra_env}
${extra_limits}
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/log/monarch /tmp
NoNewPrivileges=true
PrivateTmp=true
StandardOutput=journal
StandardError=journal
SyslogIdentifier=${track}-worker

[Install]
WantedBy=multi-user.target
EOF
    sudo chmod 644 "$SERVICE_DIR/${track}-worker-daemon.service"
}

install_worker_unit "alp" "Project Monarch Track 00 ALP Worker Daemon (Memory Bus & Context)" "alp_worker_daemon_v2.py"
install_worker_unit "hce" "Project Monarch Track 01 HCE Worker Daemon (Thermal & RAM Monitor)" "hce_worker_daemon_v2.py"
install_worker_unit "shem" "Project Monarch Track 02 Shem Worker Daemon (Regex Soldering & Accessibility)" "shem_worker_daemon_v2.py"
install_worker_unit "shaun" "Project Monarch Track 03 Shaun Worker Daemon (Local LLM & OpenSCAD CAD)" "shaun_worker_daemon_v2.py" \
    $'Environment=LLAMA_CPP_HOST=http://127.0.0.1:8080\nEnvironment=OPENSCAD_BIN=/usr/bin/openscad' \
    $'LimitNOFILE=65536\nMemoryHigh=12G\nMemoryMax=16G'

# Fix canonical numbered queue names in generated unit files
sudo sed -i 's/PGMQ_QUEUE=pgmq_track_alp/PGMQ_QUEUE=pgmq_track_00_alp/' "$SERVICE_DIR/alp-worker-daemon.service"
sudo sed -i 's/PGMQ_QUEUE=pgmq_track_hce/PGMQ_QUEUE=pgmq_track_01_hce/' "$SERVICE_DIR/hce-worker-daemon.service"
sudo sed -i 's/PGMQ_QUEUE=pgmq_track_shem/PGMQ_QUEUE=pgmq_track_02_shem/' "$SERVICE_DIR/shem-worker-daemon.service"
sudo sed -i 's/PGMQ_QUEUE=pgmq_track_shaun/PGMQ_QUEUE=pgmq_track_03_shaun/' "$SERVICE_DIR/shaun-worker-daemon.service"

sudo chmod 644 "$SERVICE_DIR/solenoid-splice-listener.service"
sudo systemctl daemon-reload
sudo systemctl enable solenoid-splice-listener.service alp-worker-daemon.service hce-worker-daemon.service shem-worker-daemon.service shaun-worker-daemon.service

echo "=== Systemd Service Installation Complete ==="
