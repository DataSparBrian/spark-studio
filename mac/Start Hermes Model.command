#!/bin/bash
# Start Hermes' model on the node and walk away (studio/hermes-up.sh - detached tmux session "hermes-model").
# Refuses while the studio runs. Watch it: ssh <node> -t tmux attach -t hermes-model   (leave: Ctrl-b d)
CONF="$HOME/.config/spark-studio/mac.env"; [ -f "$CONF" ] && . "$CONF"   # SPARK_STUDIO_NODE=<your node's ssh name>
NODE="${SPARK_STUDIO_NODE:-}"
[ -n "$NODE" ] || { echo "Set SPARK_STUDIO_NODE=<your node's ssh name> in $CONF first."; read -rp "Press Return to close."; exit 1; }
ssh "$NODE" studio/hermes-up.sh
rc=$?
[ $rc = 0 ] && echo "Ready when this shows hermes \"ready\":  ssh $NODE studio/status.sh"
echo "You can close this window."
exit $rc
