"""Build "LAB Text to Video FP8 vN": Wan 2.2 14B text-to-video, then (optionally) SeedVR2 7B video restore + upscale.
usage: make_wan_t2v_app.py <video_wan2_2_14B_t2v.json> <utility_seedvr2_7b_int8_upscale_image.json> <out_dir> <ver>

Wan 2.2 T2V A14B is Apache-2.0 (as are the lightx2v 4-step v1.1 LoRAs); LAB lane by design (2026-11-23),
output LAB-NC_*.mp4.
- frame size: core ResolutionSelector(aspect ratio, 0.9 MP = Wan's 720p training size, multiple of 32) ->
  EmptyHunyuanLatentVideo width/height. Only the aspect ratio is an app input.
- experts: fp8_scaled high-noise + low-noise ("FP8" in the name; fp16 was ~17% slower, different but not better
  results per seed - FP8 chosen 2026-11-23); "Fast" = the template's own 4-step LoRA path; off = 20 steps, CFG 3.5.
- high resolution + an optional LAB LoRA pair from node settings: wanlib (shared with Photo to Video).
- 16 fps; frames = floor(seconds x 16) + 1."""
import sys
from applib import Graph
from wanlib import LAB_VIDEO_LORAS, LAB_VIDEO_LORA_LABEL, add_lora_pair, add_seedvr2_upscale

wan_tpl, sv_tpl, out_dir, ver = sys.argv[1:5]

g = Graph(wan_tpl).flatten(128)
SAVE, POS, LATENT, SAMPLER_HI, DEC, CREATE = 80, 89, 74, 81, 87, 88
UNET_HI, UNET_LO, SW_HI, SW_LO, DURATION, FAST = 75, 76, 120, 121, 126, 129
g.widget(UNET_HI, 0, "wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors")
g.widget(UNET_LO, 0, "wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors")

x, y = g.nodes[LATENT]["pos"]
res = g.add("ResolutionSelector", outputs=[("width", "INT"), ("height", "INT")],
            widgets=["16:9 (Widescreen)", 0.9, 32], pos=(x - 400, y), title="Wan render size (720p class)")
lat_in = [e["name"] for e in g.nodes[LATENT]["inputs"]]
for name, slot in (("width", 0), ("height", 1)):
    g.unlink_target(LATENT, lat_in.index(name))
    g.link(res, slot, LATENT, lat_in.index(name), "INT")

up, upscale = add_seedvr2_upscale(g, sv_tpl, DEC, CREATE, switch_like=SW_HI, pos=(x - 400, y + 300))
# optional LAB LoRA pair from node settings (STUDIO_LAB_VIDEO_LORAS); no input at all when unset
vlora = add_lora_pair(g, SW_HI, SW_LO, LAB_VIDEO_LORAS, LAB_VIDEO_LORA_LABEL, pos=(x - 400, y + 400)) if LAB_VIDEO_LORAS else None

g.widget(POS, 0, "")
g.widget(DURATION, 0, 5)
g.widget(FAST, 0, True)
g.widget(SAVE, 0, "video/LAB-NC_text_to_video")
assert g.nodes[SAMPLER_HI]["widgets_values"][2] == "randomize"
g.label_widget(POS, "text", "Describe the video (LAB - not for client work)", "STRING")
g.label_widget(res, "aspect_ratio", "Shape", "COMBO")
g.label_widget(DURATION, "value", "Length in seconds (16 fps)", "FLOAT")
g.label_widget(FAST, "value", "Fast (4-step LoRA; off = 20-step quality, ~5x slower)", "BOOLEAN")
g.label_widget(SAMPLER_HI, "noise_seed", "Seed", "INT")
g.save(f"{out_dir}/LAB Text to Video FP8 v{ver}.json",
       app_inputs=[(POS, "text"), (res, "aspect_ratio"), (DURATION, "value"), (FAST, "value")] + ([(vlora, "value")] if vlora else []) + [
                   (up, "value"), (upscale, "scale_by"), (SAMPLER_HI, "noise_seed")],
       app_outputs=[SAVE])
