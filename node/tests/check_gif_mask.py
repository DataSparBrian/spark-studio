"""Check GIF Clarity's optional mask (run INSIDE the container):
    docker exec -i studio-test python3 - <src.gif> <out.gif> [mask.png] < tests/check_gif_mask.py
Compares every output frame with a plain lanczos upscale of the source frame. Outside the painted area the app
keeps the original (just enlarged), so diff there should be ~0 (GIF palette noise only); inside it should be larger.
Without a mask the whole frame is processed. Prints mean |diff| inside / outside (8-bit levels) and frame stats."""
import sys
import numpy as np
from PIL import Image, ImageSequence, ImageFilter

src, out = sys.argv[1], sys.argv[2]
mask = sys.argv[3] if len(sys.argv) > 3 else None
S = [f.convert("RGB") for f in ImageSequence.Iterator(Image.open(src))]
O = Image.open(out)
O_frames = [f.convert("RGB") for f in ImageSequence.Iterator(O)]
W, H = O_frames[0].size
print(f"frames src={len(S)} out={len(O_frames)} size {S[0].size} -> {(W, H)} loop={O.info.get('loop')}")
if mask:
    a = Image.open(mask).convert("RGBA").getchannel("A").resize((W, H), Image.NEAREST)
    painted = np.asarray(a) < 128
    # stay clear of the feathered edge
    inner = np.asarray(Image.fromarray(painted.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(15))) > 0
    outer = np.asarray(Image.fromarray(painted.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(31))) == 0
else:
    inner = np.ones((H, W), bool); outer = None
di, do = [], []
for s, o in zip(S, O_frames):
    ref = np.asarray(s.resize((W, H), Image.LANCZOS), np.float32)
    d = np.abs(np.asarray(o, np.float32) - ref).mean(-1)
    di.append(d[inner].mean())
    if outer is not None:
        do.append(d[outer].mean())
print(f"inside painted: {np.mean(di):.2f}" + (f"   outside: {np.mean(do):.2f}" if do else "  (no mask: whole frame)"))
