#!/bin/bash
# Start the LAB (NON-COMMERCIAL) studio on the node (no-op if already running), open the tunnel, open a fresh incognito window.
CONF="$HOME/.config/spark-studio/mac.env"; [ -f "$CONF" ] && . "$CONF"   # SPARK_STUDIO_NODE=<your node's ssh name>
NODE="${SPARK_STUDIO_NODE:-}"
[ -n "$NODE" ] || { echo "Set SPARK_STUDIO_NODE=<your node's ssh name> in $CONF first."; read -rp "Press Return to close."; exit 1; }
ssh "$NODE" studio/studio-up.sh --lab || { echo "Studio failed to start."; read -rp "Press Return to close."; exit 1; }
if ! lsof -nP -iTCP:18188 -sTCP:LISTEN >/dev/null 2>&1; then
  ssh -f -N -o ExitOnForwardFailure=yes -L 18188:127.0.0.1:8188 "$NODE"
fi
open -na "Google Chrome" --args --incognito http://127.0.0.1:18188/
echo "LAB studio open: every regular app plus the LAB apps. Anything named LAB uses NON-COMMERCIAL models -"
echo "never for client work. Stop it with 'Stop Studio (commercial or LAB)'."
