#!/bin/bash
# Erase every upload, output and job history entry on the node - commercial or LAB, whichever is running.
# The studio stays up.
CONF="$HOME/.config/spark-studio/mac.env"; [ -f "$CONF" ] && . "$CONF"   # SPARK_STUDIO_NODE=<your node's ssh name>
NODE="${SPARK_STUDIO_NODE:-}"
[ -n "$NODE" ] || { echo "Set SPARK_STUDIO_NODE=<your node's ssh name> in $CONF first."; read -rp "Press Return to close."; exit 1; }
P=$(ssh "$NODE" "docker inspect -f '{{index .Config.Labels \"spark-studio.profile\"}}' studio 2>/dev/null")
echo "Running: ${P:-nothing} studio. This permanently erases all uploads, outputs and history in it."
read -rp "Type PURGE to continue: " ans
[ "$ans" = "PURGE" ] || { echo "Cancelled."; exit 0; }
ssh "$NODE" studio/studio-purge.sh && echo "Done. Close your studio incognito windows to clear the browser side too."
read -rp "Press Return to close."
