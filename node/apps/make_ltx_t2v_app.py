"""Build "LAB Text to Video LTX vN" from ComfyUI's bundled LTX-2.5 text-to-video template.
usage: make_ltx_t2v_app.py <video_ltx2_5_t2v.json> <out_dir> <version>

LAB lane (LTX-2.x Community License + Lightricks AUP: no sexually explicit output).
LTX-2.5 22B distilled (int8) renders at half size; its x2 latent upscaler brings it to full size.
- frame size: the template's own ResolutionSelector, default 2.1 MP (~1080p), multiple 64 (half-size stage stays
  divisible by 32); shape and megapixels are app inputs.
- shared edits in ltxlib: no prompt-enhancer model, silent mp4, frames = seconds x 24 + 1."""
import sys
from applib import Graph
from ltxlib import NOISE1, PROMPT, DURATION, SIZE_LABEL, common_labels, drive_size, strip_enhancer_and_audio

tpl, out_dir, ver = sys.argv[1], sys.argv[2], sys.argv[3]
g = Graph(tpl).flatten(405)
SAVE, SELECTOR = 75, 409
strip_enhancer_and_audio(g)
g.nodes[SELECTOR]["widgets_values"] = ["16:9 (Widescreen)", 2.1, 64]
drive_size(g, SELECTOR)

g.widget(SAVE, 0, "video/LAB-NC_text_to_video_ltx")
common_labels(g, "Describe the video (LAB - not for client work)")
g.label_widget(SELECTOR, "aspect_ratio", "Shape", "COMBO")
g.label_widget(SELECTOR, "megapixels", SIZE_LABEL, "FLOAT")
g.save(f"{out_dir}/LAB Text to Video LTX v{ver}.json",
       app_inputs=[(PROMPT, "value"), (SELECTOR, "aspect_ratio"), (SELECTOR, "megapixels"), (DURATION, "value"),
                   (NOISE1, "noise_seed")],
       app_outputs=[SAVE])
