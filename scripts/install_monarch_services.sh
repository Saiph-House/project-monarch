#!/usr/bin/env bash
# ==============================================================================
# Project Monarch - Systemd Service Unit Installation & Deployment Script
# Configures auto-restarting systemd unit files for:
#   1. solenoid-splice-listener.service (Level 0 Hardware Kill-Switch)
#   2. shem-worker-daemon.service         (Track 02: Regex Soldering & Accessibility)
#   3. synth-worker-daemon.service        (Track 03: Local LLM & OpenSCAD CAD)
# ==============================================================================

set -euo pipefail

INSTALL_DIR="/opt/monarch/daemons"
SERVICE_DIR="/etc/systemd/system"
MONARCH_USER="monarch"
MONARCH_GROUP="monarch"

echo "=== Initializing Project Monarch Systemd Setup ==="

# Ensure monarch service user and directory exist
if ! id "$MONARCH_USER" &>/dev/null; then
    echo "[+] Creating system user $MONARCH_USER..."
    sudo useradd -r -s /usr/sbin/nologin -G gpio,dialout "$MONARCH_USER" || true
fi

sudo mkdir -p "$INSTALL_DIR"
sudo mkdir -p /var/log/monarch

# ------------------------------------------------------------------------------
# 1. Solenoid Splice Relay Listener Service (Level 0 Hardware Kill-Switch)
# ------------------------------------------------------------------------------
cat <<'EOF' | sudo tee "$SERVICE_DIR/solenoid-splice-listener.service" > /dev/null
[Unit]
Description=Project Monarch Solenoid Splice Listener Daemon (Level 0 Hardware Kill-Switch)
Documentation=https://github.com/project-monarch/docs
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

# Environment Variables
Environment=PYTHONUNBUFFERED=1
Environment=PUB_SUB_URL=tcp://127.0.0.1:5555
Environment=RELAY_GPIO_PIN=17

# Hardening & Security
ProtectSystem=full
ProtectHome=true
NoNewPrivileges=false

# Logging
StandardOutput=journal
StandardError=journal
SyslogIdentifier=solenoid-splice

[Install]
WantedBy=multi-user.target
EOF

# ------------------------------------------------------------------------------
# 2. Track 02 SHEM Worker Daemon Service (Regex Soldering & Accessibility)
# ------------------------------------------------------------------------------
cat <<'EOF' | sudo tee "$SERVICE_DIR/shem-worker-daemon.service" > /dev/null
[Unit]
Description=Project Monarch Track 02 SHEM Worker Daemon (Regex Soldering & Accessibility)
Documentation=https://github.com/project-monarch/docs
After=network.target postgresql.service
Wants=postgresql.service

[Service]
Type=simple
User=monarch
Group=monarch
WorkingDirectory=/opt/monarch/daemons
ExecStart=/usr/bin/python3 /opt/monarch/daemons/shem_worker_daemon.py
Restart=always
RestartSec=5s

# Environment Variables
Environment=PYTHONUNBUFFERED=1
Environment=DATABASE_URL=postgresql://monarch_app:monarch_secure_pass@localhost:5432/monarch_db
Environment=WORKER_ID=shem-worker-node-01
Environment=POLL_INTERVAL_SEC=1.0

# Hardening & Process Safety
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/log/monarch /tmp
NoNewPrivileges=true
PrivateTmp=true

# Logging
StandardOutput=journal
StandardError=journal
SyslogIdentifier=shem-worker

[Install]
WantedBy=multi-user.target
EOF

# ------------------------------------------------------------------------------
# 3. Track 03 Synth Worker Daemon Service (Local LLM & OpenSCAD Synthesis)
# ------------------------------------------------------------------------------
cat <<'EOF' | sudo tee "$SERVICE_DIR/synth-worker-daemon.service" > /dev/null
[Unit]
Description=Project Monarch Track 03 Synth Worker Daemon (Local LLM & OpenSCAD CAD)
Documentation=https://github.com/project-monarch/docs
After=network.target postgresql.service
Wants=postgresql.service

[Service]
Type=simple
User=monarch
Group=monarch
WorkingDirectory=/opt/monarch/daemons
ExecStart=/usr/bin/python3 /opt/monarch/daemons/synth_worker_daemon.py
Restart=always
RestartSec=5s

# Environment Variables
Environment=PYTHONUNBUFFERED=1
Environment=DATABASE_URL=postgresql://monarch_app:monarch_secure_pass@localhost:5432/monarch_db
Environment=WORKER_ID=synth-worker-node-01
Environment=LLAMA_CPP_HOST=http://127.0.0.1:8080
Environment=OPENSCAD_BIN=/usr/bin/openscad
Environment=POLL_INTERVAL_SEC=1.0

# Resource Limits
LimitNOFILE=65536
MemoryHigh=12G
MemoryMax=16G

# Hardening & Process Safety
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/log/monarch /tmp
NoNewPrivileges=true
PrivateTmp=true

# Logging
StandardOutput=journal
StandardError=journal
SyslogIdentifier=synth-worker

[Install]
WantedBy=multi-user.target
EOF

echo "[+] Setting permissions on unit files..."
sudo chmod 644 "$SERVICE_DIR/solenoid-splice-listener.service"
sudo chmod 644 "$SERVICE_DIR/shem-worker-daemon.service"
sudo chmod 644 "$SERVICE_DIR/synth-worker-daemon.service"

echo "[+] Reloading systemd daemon..."
sudo systemctl daemon-reload

echo "[+] Enabling systemd services for auto-restart on boot..."
sudo systemctl enable solenoid-splice-listener.service
sudo systemctl enable shem-worker-daemon.service
sudo systemctl enable synth-worker-daemon.service

echo "=== Systemd Service Installation Complete ==="
echo "To start services:"
echo "  sudo systemctl start solenoid-splice-listener shem-worker-daemon synth-worker-daemon"
echo "To check status:"
echo "  sudo systemctl status solenoid-splice-listener shem-worker-daemon synth-worker-daemon"
