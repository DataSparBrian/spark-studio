"""Regression test for SparkPadEdges memory (2026-10-24: a full-photo 131 px CPU blur ran on every Pose by Skeleton
run, even with no padding - 17.8 GB at 512 px, >40 GB at 1024 px - and earlyoom killed ComfyUI on real photos).
Runs the node directly (no studio needed) on synthetic tensors, inside the image, under a 4 GB memory cap:
  docker run --rm --memory 4g --memory-swap 4g --entrypoint python3 \
    -v "$HOME/spark-studio/nodes/spark_gif:/opt/ComfyUI/custom_nodes/spark_gif:ro" \
    -v "$HOME/spark-studio/tests/check_pad_edges.py:/t.py:ro" spark-studio:current /t.py
Exit 137 (no output after a case) = over the cap = regression. Synthetic data only (no images at all)."""
import importlib.util
import resource
import sys

import torch

sys.path.insert(0, "/opt/ComfyUI")
spec = importlib.util.spec_from_file_location("spark_gif", "/opt/ComfyUI/custom_nodes/spark_gif/__init__.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
node = mod.SparkPadEdges()
peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
torch.manual_seed(0)
fails = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name, flush=True)
    if not ok:
        fails.append(name)


# 1. No padding (the default on every Pose by Skeleton run): exact passthrough, all-zero mask.
img = torch.rand(1, 3000, 4000, 3)
out, mask = node.pad(img, 0, 0, 0, 0, 24)
check("no-pad 4000x3000: output identical to input", torch.equal(out, img))
check("no-pad: mask all zero, shape (1,3000,4000)", tuple(mask.shape) == (1, 3000, 4000) and not mask.any())
print("  peak_rss_mb=%d" % peak(), flush=True)

# 2. Padding a large photo: photo pixels untouched, padded area filled, mask 1 in the padding, feathered inside.
L, T, R, B = 0, 256, 128, 0
out, mask = node.pad(img, L, T, R, B, 24)
check("pad 4000x3000: output shape", tuple(out.shape) == (1, 3000 + T + B, 4000 + L + R, 3))
check("pad: photo pixels unchanged", torch.equal(out[:, T:T + 3000, L:L + 4000], img))
check("pad: padded area finite, in [0,1]", bool(torch.isfinite(out).all()) and out.min() >= 0 and out.max() <= 1)
check("pad: padded area is a smooth blur (low variance)", float(out[:, :T // 2].std()) < 0.5 * float(img.std()))
check("pad: mask 1 in padding, 0 deep inside", bool((mask[:, :T] == 1).all()) and bool((mask[:, T + 100:, :3900] == 0).all()))
check("pad: mask feathered at the photo's top edge", 0 < float(mask[0, T + 1, 2000]) < 1)
print("  peak_rss_mb=%d" % peak(), flush=True)

# 3. Batch (GIF-like frames), small, padded on all sides.
frames = torch.rand(3, 300, 200, 3)
out, mask = node.pad(frames, 40, 40, 40, 40, 8)
check("batch of 3 padded: shape", tuple(out.shape) == (3, 380, 280, 3) and tuple(mask.shape) == (1, 380, 280))

check("peak memory under 3 GB", peak() < 3072)
print("peak_rss_mb=%d  %s" % (peak(), "ALL PASS" if not fails else "FAILED: " + ", ".join(fails)))
sys.exit(1 if fails else 0)
