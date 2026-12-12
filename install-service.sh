#!/usr/bin/env bash
#
# Install the Channel Footer Bot as a systemd service, so it runs 24/7 and
# restarts automatically on crash or reboot.
#
#   sudo ./install-service.sh              install and start
#   sudo ./install-service.sh --uninstall  stop and remove
#
# All paths are detected automatically — nothing to edit by hand.

set -euo pipefail

SERVICE_NAME="tg-footer-bot"
UNIT_PATH="/etc/systemd/system/${SERVICE_NAME}.service"

RED=$'\033[31m'; GREEN=$'\033[32m'; YELLOW=$'\033[33m'; RESET=$'\033[0m'
die() { echo "${RED}Error:${RESET} $*" >&2; exit 1; }
info() { echo "${GREEN}==>${RESET} $*"; }

[ "$(id -u)" -eq 0 ] || die "Run this with sudo:  sudo ./install-service.sh"

# The directory this script lives in = the project directory.
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# --- Uninstall path --------------------------------------------------------- #
if [ "${1:-}" = "--uninstall" ]; then
    info "Stopping and removing the service ..."
    systemctl disable --now "$SERVICE_NAME" 2>/dev/null || true
    rm -f "$UNIT_PATH"
    systemctl daemon-reload
    echo "${GREEN}Service removed.${RESET} Your files in $PROJECT_DIR are untouched."
    exit 0
fi

# --- Who should the bot run as? --------------------------------------------- #
# Prefer the user who invoked sudo, never root if we can avoid it.
RUN_USER="${SUDO_USER:-root}"
RUN_GROUP="$(id -gn "$RUN_USER")"

# --- Sanity checks ----------------------------------------------------------- #
[ -f "$PROJECT_DIR/bot.py" ] || die "bot.py not found in $PROJECT_DIR"

# --- Locate the env file (any *.env name is fine, e.g. FirmaNNGLPbot.env) ---- #
# Override with:  sudo ENV_FILE=FirmaNNGLPbot.env ./install-service.sh
ENV_FILE="${ENV_FILE:-}"
if [ -n "$ENV_FILE" ]; then
    case "$ENV_FILE" in /*) : ;; *) ENV_FILE="$PROJECT_DIR/$ENV_FILE" ;; esac
elif [ -f "$PROJECT_DIR/.env" ]; then
    ENV_FILE="$PROJECT_DIR/.env"
else
    candidates=()
    for f in "$PROJECT_DIR"/*.env; do
        [ -e "$f" ] || continue
        case "$f" in *.example) continue ;; esac
        candidates+=("$f")
    done
    if [ "${#candidates[@]}" -eq 1 ]; then
        ENV_FILE="${candidates[0]}"
    elif [ "${#candidates[@]}" -gt 1 ]; then
        echo "${YELLOW}Several .env files found:${RESET}"
        printf '  %s\n' "${candidates[@]}"
        die "Pick one:  sudo ENV_FILE=$(basename "${candidates[0]}") ./install-service.sh"
    else
        die "No config file found in $PROJECT_DIR — create it first (see README step 3)."
    fi
fi
[ -f "$ENV_FILE" ] || die "Config file not found: $ENV_FILE"

PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"
if [ ! -x "$PYTHON_BIN" ]; then
    echo "${YELLOW}No virtualenv found — creating one ...${RESET}"
    sudo -u "$RUN_USER" python3 -m venv "$PROJECT_DIR/.venv" \
        || die "Could not create venv. Try: sudo apt install -y python3-venv"
    sudo -u "$RUN_USER" "$PYTHON_BIN" -m pip install --quiet -r "$PROJECT_DIR/requirements.txt"
fi
"$PYTHON_BIN" -c 'import re; from importlib.metadata import version; m=re.match(r"^(\d+)\.(\d+)", version("python-telegram-bot")); assert m and (21,6) <= tuple(map(int,m.groups())) < (22,0)' 2>/dev/null \
    || die "python-telegram-bot >=21.6,<22 missing. Run: $PYTHON_BIN -m pip install -r requirements.txt"

# systemd's EnvironmentFile is NOT a shell: it cannot handle 'export' or quotes
# spanning lines. Warn about the common mistakes.
if grep -qE '^\s*export ' "$ENV_FILE"; then
    die "$ENV_FILE contains 'export' lines. systemd can't parse those — write plain KEY=value."
fi
# The service runs as RUN_USER, so make its config readable only by that account.
chown "$RUN_USER:$RUN_GROUP" "$ENV_FILE"
chmod 600 "$ENV_FILE"

info "Project   : $PROJECT_DIR"
info "Config    : $ENV_FILE"
info "Run as    : $RUN_USER:$RUN_GROUP"
info "Python    : $PYTHON_BIN"

# --- Write the unit file ------------------------------------------------------ #
info "Writing $UNIT_PATH ..."
cat > "$UNIT_PATH" <<UNIT
[Unit]
# Human-readable name shown by 'systemctl status'
Description=Telegram Channel Footer Bot
Documentation=file://$PROJECT_DIR/README.md
# Don't start until the network is actually usable
After=network-online.target
Wants=network-online.target
# Stop retrying after repeated failures instead of restarting forever.
StartLimitBurst=5
StartLimitIntervalSec=60

[Service]
Type=simple
User=$RUN_USER
Group=$RUN_GROUP
WorkingDirectory=$PROJECT_DIR

# Loads BOT_TOKEN / OWNER_ID. NOTE: parsed by systemd, not bash:
# plain KEY=value lines only, no 'export', no \$VAR expansion.
EnvironmentFile=$ENV_FILE

ExecStart=$PYTHON_BIN $PROJECT_DIR/bot.py

# Restart on any exit (crash, network drop, Telegram hiccup)
Restart=always
RestartSec=5
# Send stdout/stderr to the journal
StandardOutput=journal
StandardError=journal
SyslogIdentifier=$SERVICE_NAME

# --- Light hardening: the bot only needs to read its folder and reach the net.
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
# The bot stores state.json in PROJECT_DIR, which may live under the user's home.
# Keep the rest of the filesystem read-only, but allow writes in the project folder:
ReadWritePaths=$PROJECT_DIR

[Install]
WantedBy=multi-user.target
UNIT

chmod 644 "$UNIT_PATH"

# --- Enable and start ---------------------------------------------------------- #
info "Reloading systemd ..."
systemctl daemon-reload

info "Enabling at boot and starting now ..."
systemctl enable --now "$SERVICE_NAME"

sleep 2
echo
if systemctl is-active --quiet "$SERVICE_NAME"; then
    echo "${GREEN}✓ Service is running.${RESET}"
else
    echo "${RED}✗ Service failed to start. Recent log:${RESET}"
    journalctl -u "$SERVICE_NAME" -n 25 --no-pager || true
fi

cat <<TIPS

Useful commands:
  sudo systemctl status $SERVICE_NAME      # is it alive?
  sudo journalctl -u $SERVICE_NAME -f      # live logs (Ctrl+C to exit)
  sudo systemctl restart $SERVICE_NAME     # after editing bot.py or your .env
  sudo systemctl stop $SERVICE_NAME        # stop until next boot
  sudo systemctl disable --now $SERVICE_NAME   # stop and don't start at boot
  sudo ./install-service.sh --uninstall    # remove completely
TIPS
