#!/bin/bash
# Start the studio. Job data lives only in RAM; the root filesystem is read-only; no container log on disk.
#   studio-up.sh          commercial profile: models/ + commercial apps
#   studio-up.sh --lab    LAB profile: superset - every commercial app plus the LAB apps (non-commercial weights
#                         in models-lab/; LAB app names start "LAB", their outputs "LAB-NC_")
# Node settings (LAN publishing, extra LAB model paths): node-config.sh / node.env.example.
# Env (tests): STUDIO_NAME (studio), STUDIO_PORT (8188), STUDIO_SCRATCH (24g)
set -euo pipefail
S="$HOME/studio"; SRC="$HOME/spark-studio"
. "$SRC/node-config.sh"
NAME="${STUDIO_NAME:-studio}"; PORT="${STUDIO_PORT:-8188}"; SCRATCH="${STUDIO_SCRATCH:-24g}"
LAB=0; [ "${1:-}" = --lab ] && LAB=1
WANT=$([ $LAB = 1 ] && echo lab || echo commercial)
if docker inspect -f "{{.State.Running}}" "$NAME" 2>/dev/null | grep -q true; then
  HAVE=$(docker inspect -f '{{index .Config.Labels "spark-studio.profile"}}' "$NAME")
  if [ "$HAVE" != "$WANT" ]; then   # never hand a LAB session to client work (or the reverse) by accident
    echo "REFUSED: the running studio is the '$HAVE' profile, you asked for '$WANT'. Stop it first (Stop Studio (commercial or LAB))." >&2; exit 1
  fi
  echo "$NAME already running ($HAVE) on 127.0.0.1:$PORT (purge: studio-purge.sh)"; exit 0
fi
if [ -n "$STUDIO_EXCLUSIVE_WITH" ] && docker ps --format '{{.Names}}' | grep -qiE "$STUDIO_EXCLUSIVE_WITH"; then
  echo "REFUSED: a container matching '$STUDIO_EXCLUSIVE_WITH' (an LLM server) is running and needs the memory. Stop it first." >&2; exit 1
fi
docker rm -f "$NAME" >/dev/null 2>&1 || true  # leftover stopped container
ARGS=(); GROUPS_ADD=(); MOUNTS=(-v "$S/models:/models:ro" -v "$SRC/nodes/spark_gif:/opt/ComfyUI/custom_nodes/spark_gif:ro"
                 -v "$S/workflows:/app/workflows:ro")
PUBLISH=(-p "127.0.0.1:$PORT:8188")   # commercial: loopback only, never published
if [ $LAB = 1 ]; then   # superset: commercial apps + LAB apps, commercial models + LAB models
  MOUNTS+=(-v "$S/models-lab:/models-lab:ro" -v "$SRC/lab/extra_model_paths.yaml:/app/lab-paths.yaml:ro"
           -v "$S/workflows-lab:/app/workflows-lab:ro")
  ARGS+=(--extra-model-paths-config /app/lab-paths.yaml)
  for m in $STUDIO_LAB_MOUNTS; do MOUNTS+=(-v "$m:ro"); done
  if [ -f "$STUDIO_LAB_PATHS_LOCAL" ]; then
    MOUNTS+=(-v "$STUDIO_LAB_PATHS_LOCAL:/app/lab-paths.local.yaml:ro")
    ARGS+=(--extra-model-paths-config /app/lab-paths.local.yaml)
  fi
  if [ -n "$STUDIO_LAB_GROUP" ]; then
    gid=$(getent group "$STUDIO_LAB_GROUP" | cut -d: -f3)
    [ -n "$gid" ] || { echo "REFUSED: STUDIO_LAB_GROUP '$STUDIO_LAB_GROUP' is not a group on this host." >&2; exit 1; }
    GROUPS_ADD=(--group-add "$gid")
  fi
  # ComfyUI has no auth: anything that can reach one of these addresses can drive a LAB session.
  PUB_OK=""   # skip an address this node lacks right now (e.g. Tailscale down) instead of failing the start
  for ip in $STUDIO_LAB_PUBLISH; do
    if ip -4 -o addr show | grep -q " $ip/"; then PUBLISH+=(-p "$ip:$PORT:8188"); PUB_OK="$PUB_OK $ip"
    else echo "WARNING: $ip is not on this node right now - LAB not published there." >&2; fi
  done
fi
docker run -d --name "$NAME" --gpus all --ipc host --ulimit memlock=-1 --user 1000:1000 \
  --read-only \
  --tmpfs "/scratch:rw,size=$SCRATCH,mode=1777" \
  --tmpfs /tmp:rw,exec,size=4g,mode=1777 \
  -e TRITON_CACHE_DIR=/tmp/triton -e HF_HUB_OFFLINE=1 \
  --tmpfs /home/ubuntu:rw,size=1g,mode=1777 \
  --log-driver none \
  --label "spark-studio.profile=$WANT" \
  "${GROUPS_ADD[@]}" \
  "${MOUNTS[@]}" \
  "${PUBLISH[@]}" \
  spark-studio:current "${ARGS[@]}" >/dev/null
lan=""; if [ $LAB = 1 ]; then for ip in ${PUB_OK:-}; do lan="$lan - also on http://$ip:$PORT"; done; fi
for i in $(seq 1 90); do
  curl -sf "http://127.0.0.1:$PORT/system_stats" >/dev/null && {
    echo "$NAME up ($([ $LAB = 1 ] && echo "LAB - NOT FOR CLIENT WORK$lan" || echo commercial)): http://127.0.0.1:$PORT"; exit 0; }
  sleep 2
done
echo "$NAME did not come up" >&2; exit 1
