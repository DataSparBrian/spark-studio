"""Build "LAB Photo to Video FP8 vN": Wan 2.2 14B image-to-video, then (optionally) SeedVR2 7B video restore + upscale.
usage: make_wan_i2v_app.py <video_wan2_2_14B_i2v.json> <utility_seedvr2_7b_int8_upscale_image.json> <out_dir> <ver>

Wan 2.2 I2V A14B is Apache-2.0 (as are the lightx2v 4-step LoRAs); it sits in the LAB lane by design
(2026-11-23), output LAB-NC_*.mp4.
- the photo is the first frame; Wan renders at ~0.9 MP (its 720p training size) in the photo's own aspect ratio:
  ImageScaleToTotalPixels(0.9 MP, step 32) -> GetImageSize -> WanImageToVideo width/height.
- experts: fp8_scaled high-noise + low-noise ("FP8" in the name; the earlier fp16 build looked the same on a photo test, fp8 ~12% faster). "Fast" = the template's own 4-step LoRA
  path (lightx2v); off = 20 steps, CFG 3.5.
- high resolution + an optional LAB LoRA pair from node settings: wanlib (shared with Text to Video).
- 16 fps (Wan native); frames = seconds x 16 + 1."""
import sys
from applib import Graph
from wanlib import LAB_VIDEO_LORAS, LAB_VIDEO_LORA_LABEL, add_lora_pair, add_seedvr2_upscale

wan_tpl, sv_tpl, out_dir, ver = sys.argv[1:5]

g = Graph(wan_tpl).flatten(129)
LOAD, SAVE, WIV, CREATE, DEC, POS = 97, 108, 98, 94, 87, 93
UNET_HI, UNET_LO, SAMPLER_HI, DURATION, FAST = 95, 96, 86, 161, 131
SW_HI, SW_LO = 116, 117                          # Switch (Model) high / low: Fast toggle per expert
g.widget(UNET_HI, 0, "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors")
g.widget(UNET_LO, 0, "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors")

x, y = g.nodes[LOAD]["pos"]
scale = g.add("ImageScaleToTotalPixels", inputs=[("image", "IMAGE", None, None)], outputs=[("IMAGE", "IMAGE")],
              widgets=["lanczos", 0.9, 32], pos=(x, y + 400), title="Wan render size (720p class)")
size = g.add("GetImageSize", inputs=[("image", "IMAGE", None, None)],
             outputs=[("width", "INT"), ("height", "INT"), ("batch_size", "INT")], pos=(x + 350, y + 400))
g.link(LOAD, 0, scale, 0, "IMAGE")
g.link(scale, 0, size, 0, "IMAGE")
wiv_in = [e["name"] for e in g.nodes[WIV]["inputs"]]
for name, slot in (("width", 0), ("height", 1)):
    g.unlink_target(WIV, wiv_in.index(name))
    g.link(size, slot, WIV, wiv_in.index(name), "INT")

up, upscale = add_seedvr2_upscale(g, sv_tpl, DEC, CREATE, switch_like=SW_HI, pos=(x, y + 600))
# optional LAB LoRA pair from node settings (STUDIO_LAB_VIDEO_LORAS); no input at all when unset
vlora = add_lora_pair(g, SW_HI, SW_LO, LAB_VIDEO_LORAS, LAB_VIDEO_LORA_LABEL, pos=(x, y + 700)) if LAB_VIDEO_LORAS else None

g.widget(LOAD, 0, "")
g.widget(POS, 0, "")
g.widget(DURATION, 0, 5)
g.widget(FAST, 0, True)
g.widget(SAVE, 0, "video/LAB-NC_photo_to_video")
assert g.nodes[SAMPLER_HI]["widgets_values"][2] == "randomize"
g.label_widget(LOAD, "image", "Photo = first frame (LAB - not for client work)", "COMBO")
g.label_widget(POS, "text", "What happens (motion, camera, scene)", "STRING")
g.label_widget(DURATION, "value", "Length in seconds (16 fps)", "FLOAT")
g.label_widget(FAST, "value", "Fast (4-step LoRA; off = 20-step quality, ~5x slower)", "BOOLEAN")
g.label_widget(SAMPLER_HI, "noise_seed", "Seed", "INT")
g.save(f"{out_dir}/LAB Photo to Video FP8 v{ver}.json",
       app_inputs=[(LOAD, "image"), (POS, "text"), (DURATION, "value"), (FAST, "value")] + ([(vlora, "value")] if vlora else []) + [
                   (up, "value"), (upscale, "scale_by"), (SAMPLER_HI, "noise_seed")],
       app_outputs=[SAVE])
