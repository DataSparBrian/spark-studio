"""Build "LAB Photo to Video LTX vN" from ComfyUI's bundled LTX-2.5 image-to-video template.
usage: make_ltx_i2v_app.py <video_ltx2_5_i2v.json> <out_dir> <version>

LAB lane (LTX-2.x Community License + Lightricks AUP: no sexually explicit output). The photo is
the first frame; LTX-2.5 22B distilled (int8) renders at half size and its x2 latent upscaler brings it to full size.
- frame size follows the photo: ImageScaleToTotalPixels(megapixels, step 64) -> GetImageSize -> Width/Height, so any
  aspect ratio works. Replaces the template's fixed 16:9 selector.
- shared edits in ltxlib: no prompt-enhancer model, silent mp4, frames = seconds x 24 + 1 (always % 8 == 1)."""
import sys
from applib import Graph
from ltxlib import NOISE1, PROMPT, DURATION, SIZE_LABEL, common_labels, drive_size, strip_enhancer_and_audio

tpl, out_dir, ver = sys.argv[1], sys.argv[2], sys.argv[3]
g = Graph(tpl).flatten(398)
LOAD, SAVE, SELECTOR = 395, 75, 403
g.drop(SELECTOR)
strip_enhancer_and_audio(g)

x, y = g.nodes[LOAD]["pos"]
scale = g.add("ImageScaleToTotalPixels", inputs=[("image", "IMAGE", None, None)], outputs=[("IMAGE", "IMAGE")],
              widgets=["lanczos", 2.1, 64], pos=(x, y + 400), title="Output size")
size = g.add("GetImageSize", inputs=[("image", "IMAGE", None, None)],
             outputs=[("width", "INT"), ("height", "INT"), ("batch_size", "INT")], pos=(x + 350, y + 400))
g.link(LOAD, 0, scale, 0, "IMAGE")
g.link(scale, 0, size, 0, "IMAGE")
drive_size(g, size)

g.widget(LOAD, 0, "")
g.widget(SAVE, 0, "video/LAB-NC_photo_to_video_ltx")
common_labels(g, "What happens (motion, camera, scene)")
g.label_widget(LOAD, "image", "Photo = first frame (LAB - not for client work)", "COMBO")
g.label_widget(scale, "megapixels", SIZE_LABEL, "FLOAT")
g.save(f"{out_dir}/LAB Photo to Video LTX v{ver}.json",
       app_inputs=[(LOAD, "image"), (PROMPT, "value"), (DURATION, "value"), (scale, "megapixels"),
                   (NOISE1, "noise_seed")],
       app_outputs=[SAVE])
