#!/bin/bash
# Usage: hermes-up.sh [variant]   (no argument = the first variant in VLLM_VARIANTS)
# Optional add-on for a node that time-shares its memory with an LLM server ("Hermes' model"): starts a
# spark-vllm-docker recipe, served as "default" on :8000, in a detached tmux session "hermes-model"; returns at once
# (loading takes minutes - see status.sh, which reports the variant from /v1/models or the tmux tag).
# Variants come from VLLM_VARIANTS in node.env: "name=recipes/x.yaml name2=recipes/y.yaml".
# Refuses while the studio runs (same memory), or while the OTHER variant runs (stop it first - nothing is auto-killed).
# No-op if the asked-for variant is already up. Never stops the studio.
set -u
. "$HOME/spark-studio/node-config.sh"
[ -n "$VLLM_VARIANTS" ] || { echo "REFUSED: no VLLM_VARIANTS in ~/.config/spark-studio/node.env (see node.env.example)."; exit 2; }
VARIANT=${1:-${VLLM_VARIANTS%%=*}}
RECIPE=""; names=""
for v in $VLLM_VARIANTS; do names="$names ${v%%=*}"; [ "${v%%=*}" = "$VARIANT" ] && RECIPE=${v#*=}; done
[ -n "$RECIPE" ] || { echo "REFUSED: unknown variant '$VARIANT' (use one of:$names)."; exit 2; }
if docker ps --format '{{.Names}}' | grep -qx studio; then
  echo "REFUSED: the studio is running and needs the memory. Stop it first (Stop Studio (commercial or LAB))."; exit 1
fi
if docker ps --format '{{.Names}}' | grep -qi vllm; then
  running=$("$HOME/studio/status.sh" | sed -n 's/.*"variant":"\([^"]*\)".*/\1/p')
  if [ "$running" = "$VARIANT" ]; then echo "Hermes' model is already running ($VARIANT)."; exit 0; fi
  echo "REFUSED: Hermes' model is already running as '${running:-unknown}', you asked for '$VARIANT'. Stop it first."; exit 1
fi
if tmux has-session -t hermes-model 2>/dev/null; then   # left over from a run that exited
  echo "Replacing a stale 'hermes-model' tmux session (its vLLM is no longer running)."
  tmux kill-session -t hermes-model
fi
# --config hermes-solo.env (ETH_IF=lo): see that file - a cluster .env's ETH_IF may name a link that is down,
# and run-recipe ignores --eth-if in solo mode.
CONF="$HOME/studio/hermes-solo.env"
tmux new-session -d -s hermes-model \
  "cd ~/spark-vllm-docker && ./run-recipe.sh $RECIPE --solo --config $CONF -- --served-model-name default; echo; echo 'vLLM exited.'; exec bash"
tmux set-option -t hermes-model @variant "$VARIANT"   # read by status.sh while loading; gone with the session
echo "Started $VARIANT in tmux session 'hermes-model' on $(hostname -s). Loading takes a few minutes."
