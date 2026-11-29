#!/bin/bash
# Stop Hermes' model (spark-vllm-docker's own `launch-cluster.sh --solo stop`) and remove its tmux session.
# Nothing is lost: the model reloads on the next start.
set -u
running() { docker ps --format '{{.Names}}' | grep -qi vllm; }
if ! running && ! tmux has-session -t hermes-model 2>/dev/null; then echo "Hermes' model is not running."; exit 0; fi
if running; then
  (cd ~/spark-vllm-docker && ./launch-cluster.sh --solo stop >/dev/null 2>&1)
  for i in $(seq 1 30); do running || break; sleep 2; done
fi
tmux kill-session -t hermes-model 2>/dev/null || true
if running; then echo "Still running after 60 s - check: docker ps"; exit 1; fi
echo "Hermes' model stopped. Free memory: $(free -g | awk '/^Mem:/{print $7}') of $(free -g | awk '/^Mem:/{print $2}') GB."
