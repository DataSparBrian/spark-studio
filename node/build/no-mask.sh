#!/bin/bash
# Writes the neutral "no mask" placeholder into the RAM input dir. Opaque grey, no alpha -> SparkMaskGate reads
# "nothing painted". Run at container start and after every purge (purge empties /scratch/input).
set -euo pipefail
python3 -c "from PIL import Image; Image.new('RGB', (64, 64), (96, 96, 96)).save('/scratch/input/no-mask.png')"
