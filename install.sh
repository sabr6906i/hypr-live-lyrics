#!/usr/bin/env bash
set -euo pipefail

DEST="$HOME/.local/share/hypr-live-lyrics"
mkdir -p "$DEST"
cp backend/lyrics_daemon.py "$DEST/lyrics_daemon.py"
python3 -m venv "$DEST/.venv"
"$DEST/.venv/bin/pip" install --upgrade pip -q
"$DEST/.venv/bin/pip" install -r backend/requirements.txt -q

echo "Installed backend to $DEST"
echo "Copy quickshell/LiveLyricsWidget.qml into your Quickshell background/widgets/livelyrics/ directory."
