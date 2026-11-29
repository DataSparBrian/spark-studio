#!/bin/bash
# Throwaway test studio on port 8189 with exactly the production flags (it calls studio-up.sh).
#   tests/testenv.sh up [--lab]   start studio-test
#   tests/testenv.sh down         remove it (all its RAM data goes with it)
# Upload fixtures with tests/fixtures.py; bundled ComfyUI template media only — never client images.
set -euo pipefail
export STUDIO_NAME=studio-test STUDIO_PORT=8189 STUDIO_SCRATCH=8g
case "${1:-}" in
  up) shift; "$HOME/spark-studio/studio-up.sh" "$@";;
  down) "$HOME/spark-studio/studio-down.sh";;
  *) echo "usage: testenv.sh up [--lab] | down"; exit 2;;
esac
