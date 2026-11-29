#!/bin/bash
# One-line JSON status for the Stream Deck plugin (and humans):
#   {"studio":"off|commercial|lab","hermes":"off|loading|ready|failed","variant":"<VLLM_VARIANTS name>|other|","port":"free|busy","free_gb":N}
# hermes: ready = :8000 serves "default"; loading = vLLM container up (or its tmux session just started);
# failed = the tmux session shows "vLLM exited." with no container. Read-only, ~0.1 s.
# variant: when ready, the first VLLM_VARIANT_MATCH name whose substring is in /v1/models (ground truth); otherwise
# the @variant tag hermes-up.sh puts on its tmux session; "other" = no match; "" = off or unknown.
set -u
. "$HOME/spark-studio/node-config.sh"
names=$(docker ps --format '{{.Names}}')
studio=off
if echo "$names" | grep -qx studio; then
  studio=$(docker inspect -f '{{index .Config.Labels "spark-studio.profile"}}' studio 2>/dev/null)
  [ -n "$studio" ] || studio=commercial
fi
hermes=off; variant=""
tag() { tmux show-options -v -t hermes-model @variant 2>/dev/null; }
if echo "$names" | grep -qi vllm; then
  models=$(curl -sf -m 2 http://127.0.0.1:8000/v1/models)
  if echo "$models" | grep -q '"default"'; then
    hermes=ready
    variant=other
    for m in $VLLM_VARIANT_MATCH; do case "$models" in *"${m#*=}"*) variant=${m%%=*}; break ;; esac; done
  else hermes=loading; variant=$(tag); fi
elif tmux has-session -t hermes-model 2>/dev/null; then
  if tmux capture-pane -p -t hermes-model 2>/dev/null | grep -q 'vLLM exited.'; then hermes=failed; else hermes=loading; fi
  variant=$(tag)
fi
# port: "busy" = the studio is off but something else (e.g. another ComfyUI) holds :8188,
# so studio-up.sh would fail with "address already in use". Plugin shows PORT BUSY instead of OFF.
port=free
if [ "$studio" = off ] && ss -Hltn 'sport = :8188' 2>/dev/null | grep -q .; then port=busy; fi
free_gb=$(free -g | awk '/^Mem:/{print $7}')
printf '{"studio":"%s","hermes":"%s","variant":"%s","port":"%s","free_gb":%s}\n' "$studio" "$hermes" "$variant" "$port" "${free_gb:-0}"
