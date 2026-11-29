"""Upload test fixtures into a running studio (run INSIDE the container):
    docker exec -i studio-test python3 - < tests/fixtures.py
Sources are ComfyUI's bundled template media only (never client images)."""
import glob, io
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter

B = "http://127.0.0.1:8188"
T = "/usr/local/lib/python3.12/dist-packages/comfyui_workflow_templates_media_*/templates/"
src = lambda f: Image.open(glob.glob(T + f)[0])
rng = np.random.default_rng(7)


def up(name, im, fmt="PNG", **kw):
    b = io.BytesIO(); im.save(b, fmt, **kw)
    r = requests.post(B + "/upload/image", files={"image": (name, b.getvalue())}).json()
    print("uploaded", r["name"], getattr(im, "size", None))


def grain(im, sigma, blur=0.6):
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(blur))).astype(np.float32)
    return Image.fromarray((a + rng.normal(0, sigma, a.shape)).clip(0, 255).astype(np.uint8))


portrait = src("template_character_portrait_relighting-1.webp").convert("RGB")
up("test_grainy_portrait.jpg", grain(portrait, 9), "JPEG", quality=55)
eggs = src("api_anthropic_claude_opus_5-1.webp").convert("RGB").resize((1440, 810))
up("test_eggs.png", eggs)
m = eggs.convert("RGBA"); a = Image.new("L", m.size, 255)
ImageDraw.Draw(a).ellipse([820, 60, 1300, 420], fill=0)      # painted region = alpha 0 (Mask Editor convention)
m.putalpha(a); up("test_eggs_masked.png", m)
up("test_subject.png", src("api_bytedance_seedance1_5_text_to_video-1.webp").convert("RGB"))
up("test_pose.png", src("api_bytedance_seedream_5_0_flash_t2i-1.webp").convert("RGB"))

base = portrait.resize((320, 320)); frames, durs = [], []
for i in range(12):
    f = grain(base.crop((i * 2, i, i * 2 + 240, i + 240)), 10, 0.7)
    frames.append(f.quantize(64)); durs.append(80 if i % 2 else 140)
up("test_anim.gif", frames[0], "GIF", save_all=True, append_images=frames[1:], duration=durs, loop=0)

alpha_frames = []                                            # transparent background, moving disc
for i in range(8):
    f = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(f).ellipse([20 + i * 10, 60, 100 + i * 10, 140], fill=(220, 60, 40, 255))
    alpha_frames.append(f)
up("test_alpha.gif", alpha_frames[0], "GIF", save_all=True, append_images=alpha_frames[1:], duration=100, loop=0,
   disposal=2)

still = frames[0].convert("RGBA"); ma = Image.new("L", still.size, 255)
ImageDraw.Draw(ma).rectangle([0, 0, 119, 239], fill=0)       # left half "painted" = enhance there only
still.putalpha(ma); up("test_anim_mask.png", still)

sw = frames[0].convert("RGBA"); ma = Image.new("L", sw.size, 255)
ImageDraw.Draw(ma).rectangle([0, 165, 239, 239], fill=0)     # bottom band (sweater) "painted"
sw.putalpha(ma); up("test_anim_sweater_mask.png", sw)
