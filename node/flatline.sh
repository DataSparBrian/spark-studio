#!/bin/bash
# Remove spark-studio from this node entirely. Default is a DRY RUN that only prints what would go.
#   ./flatline.sh                 dry run
#   ./flatline.sh --yes           remove everything, models included
#   ./flatline.sh --yes --keep-models   remove everything except the model stores (models, models-lab, STUDIO_KEEP)
# Does not touch an LLM server, Docker itself, the NGC base image layers, or ~/.config/spark-studio (node settings).
set -uo pipefail
GO=0; KEEP=0
for a in "$@"; do case "$a" in --yes) GO=1;; --keep-models) KEEP=1;; *) echo "unknown arg $a"; exit 2;; esac; done
run() { if [ $GO = 1 ]; then echo "+ $*"; eval "$@"; else echo "would: $*"; fi; }
S="$HOME/studio"; SRC="$HOME/spark-studio"; TAG="# spark-studio nightly purge"
[ -f "$SRC/node-config.sh" ] && . "$SRC/node-config.sh"   # STUDIO_KEEP: extra dirs --keep-models keeps
keep=""; for d in models models-lab ${STUDIO_KEEP:-}; do keep="$keep ! -name $d"; done

run "docker rm -f studio studio-test >/dev/null 2>&1 || true"
for img in $(docker images --format '{{.Repository}}:{{.Tag}}' | grep '^spark-studio:'); do run "docker rmi -f $img"; done
for img in $(docker images -q --filter label=spark-studio | sort -u); do run "docker rmi -f $img"; done  # superseded builds
run "(crontab -l 2>/dev/null | grep -v '$TAG') | crontab -"
if [ $KEEP = 1 ]; then
  run "find '$S' -mindepth 1 -maxdepth 1$keep -exec rm -rf {} +"
else
  run "rm -rf '$S'"
fi
run "rm -rf '$SRC'"
if [ $GO = 1 ]; then
  echo; echo "== check"; docker ps -a --format '{{.Names}}' | grep -x studio || echo "no studio container"
  docker images | grep '^spark-studio' || echo "no spark-studio images"
  crontab -l 2>/dev/null | grep -F "$TAG" || echo "no nightly cron"
  for d in "$S" "$SRC"; do [ -e "$d" ] && echo "kept: $d ($(ls "$d" | tr '\n' ' '))" || echo "removed: $d"; done
  echo "Note: deleted files on an SSD are not guaranteed unrecoverable; job data never reached disk by design."
fi
