# Smoke test: degrade a stock template image, restore it with native SeedVR2 7B. Runs inside the container.
import glob, io, json, random, sys, time, requests
from PIL import Image, ImageFilter
import numpy as np
B = "http://127.0.0.1:8188"
model = sys.argv[1] if len(sys.argv) > 1 else "seedvr2_7b_fp16.safetensors"
mult = float(sys.argv[2]) if len(sys.argv) > 2 else 2
src = sys.argv[3] if len(sys.argv) > 3 else glob.glob("/usr/local/lib/python3.12/dist-packages/comfyui_workflow_templates_media_other/templates/template_character_portrait_relighting-1.webp")[0]
im = Image.open(src).convert("RGB"); w, h = im.size
im = im.resize((w * 2 // 5, h * 2 // 5), Image.BILINEAR).filter(ImageFilter.GaussianBlur(0.8))
a = np.asarray(im).astype(np.float32); a += np.random.default_rng(1).normal(0, 14, a.shape)
im = Image.fromarray(a.clip(0, 255).astype(np.uint8)); buf = io.BytesIO(); im.save(buf, "JPEG", quality=35)
up = requests.post(B + "/upload/image", files={"image": ("smoke_degraded.jpg", buf.getvalue(), "image/jpeg")}).json()
print("source", src.split("/")[-1], (w, h), "-> degraded", im.size, "uploaded", up)
p = {
 "1": {"class_type": "LoadImage", "inputs": {"image": up["name"]}},
 "2": {"class_type": "UNETLoader", "inputs": {"unet_name": model, "weight_dtype": "default"}},
 "3": {"class_type": "VAELoader", "inputs": {"vae_name": "seedvr2_ema_vae_fp16.safetensors"}},
 "4": {"class_type": "ResizeImageMaskNode", "inputs": {"input": ["1", 0], "resize_type": "scale by multiplier", "resize_type.multiplier": mult, "scale_method": "lanczos"}},
 "5": {"class_type": "SeedVR2Preprocess", "inputs": {"resized_images": ["4", 0]}},
 "6": {"class_type": "VAEEncodeTiled", "inputs": {"pixels": ["5", 0], "vae": ["3", 0], "tile_size": 512, "overlap": 128, "temporal_size": 4096, "temporal_overlap": 8}},
 "7": {"class_type": "SeedVR2Conditioning", "inputs": {"model": ["2", 0], "vae_conditioning": ["6", 0]}},
 "8": {"class_type": "KSampler", "inputs": {"model": ["2", 0], "positive": ["7", 0], "negative": ["7", 1], "latent_image": ["6", 0], "seed": 42, "steps": 1, "cfg": 1, "sampler_name": "euler", "scheduler": "simple", "denoise": 1}},
 "9": {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["8", 0], "vae": ["3", 0], "tile_size": 512, "overlap": 128, "temporal_size": 4096, "temporal_overlap": 8}},
 "10": {"class_type": "SeedVR2PostProcessing", "inputs": {"images": ["9", 0], "original_resized_images": ["4", 0], "color_correction_method": "lab"}},
 "11": {"class_type": "SaveImage", "inputs": {"images": ["10", 0], "filename_prefix": "smoke_restored"}},
}
r = requests.post(B + "/prompt", json={"prompt": p}).json(); print("queued", r)
pid = r["prompt_id"]; t0 = time.time()
while True:
    h = requests.get(f"{B}/history/{pid}").json()
    if pid in h: break
    time.sleep(2)
st = h[pid]["status"]; print("status", st.get("status_str"), "secs", round(time.time() - t0, 1))
for m in st.get("messages", []):
    if m[0] == "execution_error": print("ERROR", json.dumps(m[1])[:1500])
print("outputs", json.dumps(h[pid].get("outputs"))[:400])
