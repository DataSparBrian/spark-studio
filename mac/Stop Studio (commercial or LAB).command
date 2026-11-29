#!/bin/bash
# Shut the studio down on the node - commercial or LAB, whichever is running (erases all job data, frees memory) -
# and close the tunnel.
CONF="$HOME/.config/spark-studio/mac.env"; [ -f "$CONF" ] && . "$CONF"   # SPARK_STUDIO_NODE=<your node's ssh name>
NODE="${SPARK_STUDIO_NODE:-}"
[ -n "$NODE" ] || { echo "Set SPARK_STUDIO_NODE=<your node's ssh name> in $CONF first."; read -rp "Press Return to close."; exit 1; }
P=$(ssh "$NODE" "docker inspect -f '{{index .Config.Labels \"spark-studio.profile\"}}' studio 2>/dev/null")
echo "Running: ${P:-nothing} studio. Stopping erases all uploads, outputs and history in it."
read -rp "Type STOP to continue: " ans
[ "$ans" = "STOP" ] || { echo "Cancelled."; exit 0; }
ssh "$NODE" studio/studio-down.sh
pkill -f '18188:127.0.0.1:8188' && echo "Tunnel closed."
echo "Close your studio incognito windows to clear the browser side too."
read -rp "Press Return to close."
