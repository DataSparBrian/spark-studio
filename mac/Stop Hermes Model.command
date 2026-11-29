#!/bin/bash
# Stop Hermes' model on the node (studio/hermes-down.sh) and free its memory for the studio.
CONF="$HOME/.config/spark-studio/mac.env"; [ -f "$CONF" ] && . "$CONF"   # SPARK_STUDIO_NODE=<your node's ssh name>
NODE="${SPARK_STUDIO_NODE:-}"
[ -n "$NODE" ] || { echo "Set SPARK_STUDIO_NODE=<your node's ssh name> in $CONF first."; read -rp "Press Return to close."; exit 1; }
ssh "$NODE" studio/hermes-down.sh
rc=$?
echo "You can close this window."
exit $rc
