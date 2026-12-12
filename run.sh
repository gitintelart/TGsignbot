#!/usr/bin/env bash
#
# One-command launcher for the Channel Footer Bot.
#
#   ./run.sh            create venv if needed, install deps, check config, run bot
#   ./run.sh --check    run the configuration check only
#
# Works whether your system calls it `python3` or `python`.

set -euo pipefail
cd "$(dirname "$0")"

RED=$'\033[31m'; GREEN=$'\033[32m'; YELLOW=$'\033[33m'; RESET=$'\033[0m'
die() { echo "${RED}Error:${RESET} $*" >&2; exit 1; }
info() { echo "${GREEN}==>${RESET} $*"; }

# --- 1. Find a usable Python interpreter ----------------------------------- #
PY=""
for candidate in python3 python py; do
    if command -v "$candidate" >/dev/null 2>&1; then
        if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then
            PY="$candidate"
            break
        fi
    fi
done

if [ -z "$PY" ]; then
    die "No Python 3.10+ found on this machine.
       Debian/Ubuntu:  sudo apt update && sudo apt install -y python3 python3-venv python3-pip
       Fedora/RHEL:    sudo dnf install -y python3 python3-pip
       macOS:          brew install python"
fi
info "Using $($PY -V) at $(command -v "$PY")"

# --- 2. Create the virtualenv if it isn't there ----------------------------- #
if [ ! -x ".venv/bin/python" ]; then
    info "Creating virtual environment in .venv ..."
    if ! "$PY" -m venv .venv 2>/tmp/venv_err.txt; then
        cat /tmp/venv_err.txt >&2 || true
        die "Could not create the virtualenv.
       On Debian/Ubuntu this usually means the venv module is missing:
           sudo apt update && sudo apt install -y python3-venv
       Then run ./run.sh again.
       (Or skip the venv:  pip3 install --user -r requirements.txt && python3 bot.py)"
    fi
fi

VENV_PY=".venv/bin/python"
[ -x "$VENV_PY" ] || VENV_PY=".venv/Scripts/python.exe"   # Git Bash on Windows
[ -x "$VENV_PY" ] || die "Virtualenv looks broken. Delete the .venv folder and re-run ./run.sh"

# --- 3. Install / update dependencies --------------------------------------- #
if ! "$VENV_PY" -c 'import re; from importlib.metadata import version; m=re.match(r"^(\d+)\.(\d+)", version("python-telegram-bot")); assert m and (21,6) <= tuple(map(int,m.groups())) < (22,0)' >/dev/null 2>&1; then
    info "Installing dependencies ..."
    "$VENV_PY" -m pip install --quiet --upgrade pip
    "$VENV_PY" -m pip install --quiet -r requirements.txt
fi

# --- 4. Locate and load the env file ----------------------------------------- #
# Priority: 1) ENV_FILE variable  2) ./.env  3) any single *.env file here
#           (so FirmaNNGLPbot.env, mybot.env, etc. all work)
ENV_FILE="${ENV_FILE:-}"

if [ -z "$ENV_FILE" ]; then
    if [ -f .env ]; then
        ENV_FILE=".env"
    else
        # Collect *.env candidates, excluding the .env.example template.
        candidates=()
        for f in *.env; do
            [ -e "$f" ] || continue
            case "$f" in *.example) continue ;; esac
            candidates+=("$f")
        done

        if [ "${#candidates[@]}" -eq 1 ]; then
            ENV_FILE="${candidates[0]}"
            echo "${YELLOW}Using config file: $ENV_FILE${RESET}"
        elif [ "${#candidates[@]}" -gt 1 ]; then
            echo "${YELLOW}Several .env files found:${RESET}"
            printf '  %s\n' "${candidates[@]}"
            die "Pick one explicitly:  ENV_FILE=${candidates[0]} ./run.sh"
        elif [ -f .env.example ]; then
            cp .env.example .env
            chmod 600 .env
            ENV_FILE=".env"
            echo "${YELLOW}Created .env from the template.${RESET}"
            die "Now edit .env and put your BOT_TOKEN (and OWNER_ID) in it, then re-run ./run.sh"
        else
            die "No config file found. Copy .env.example to .env and fill it in."
        fi
    fi
fi

[ -f "$ENV_FILE" ] || die "Config file '$ENV_FILE' does not exist in $(pwd)"

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

# --- 5. Pre-flight check, then run ------------------------------------------- #
info "Checking configuration ..."
"$VENV_PY" check_setup.py || die "Configuration check failed — fix the issues above and re-run."

if [ "${1:-}" = "--check" ]; then
    exit 0
fi

info "Starting the bot (Ctrl+C to stop) ..."
exec "$VENV_PY" bot.py
