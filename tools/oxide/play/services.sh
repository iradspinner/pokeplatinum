#!/bin/bash
# The WSL half of the play shortcut (play.ps1): starts the OxiDex server and the
# battle recorder if they are not running, and leaves them alone if they are.
#
#     bash tools/oxide/play/services.sh            start what is missing, then hold WSL open
#     bash tools/oxide/play/services.sh --check    exit 0 when both run, and start nothing
#
# The recorder used to be started by hand, and a battle nobody recorded cannot
# be had back. OXIDEX_PORT, OXIDE_RECORDER and OXIDE_RESTART are for a dry run.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${OXIDEX_PORT:-8765}"
RECORDER="${OXIDE_RECORDER:-$HOME/oxide-playtest/battle-recordings/record.py}"
RESTART="${OXIDE_RESTART:-$HERE/../encounters/restart_server.sh}"

server_up() { curl -s -m 2 -o /dev/null -f "http://127.0.0.1:$PORT/api/save"; }
# The recorder's own path, run by a Python: an editor with the file open is not it.
recorder_up() { ps -eo args= | grep -F -- "$RECORDER" | grep -qE '^[^ ]*python[0-9.]* '; }

if [ "${1:-}" = "--check" ]; then
    server_up && recorder_up
    exit
fi

if server_up; then echo "The OxiDex is running."
elif bash "$RESTART"; then echo "The OxiDex is started."
else echo "THE OXIDEX DID NOT START. The lines above say why."
fi

if recorder_up; then echo "The battle recorder is running."
elif [ ! -f "$RECORDER" ]; then echo "THERE IS NO BATTLE RECORDER at $RECORDER."
else
    setsid nohup python3 -u "$RECORDER" >> "$(dirname "$RECORDER")/record.log" 2>&1 < /dev/null &
    sleep 1
    if recorder_up; then echo "The battle recorder is started."
    else echo "THE BATTLE RECORDER DID NOT START:"; tail -n 5 "$(dirname "$RECORDER")/record.log"
    fi
fi

echo
echo "Keep this window open while you play. It keeps both of them going."
exec sleep infinity
