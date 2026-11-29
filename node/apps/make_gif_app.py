"""Build "GIF Clarity vN": SeedVR2 7B restore/upscale applied to every frame of an animated GIF as one video
(temporally consistent), saved back as a GIF with the original per-frame timings and loop count.
usage: make_gif_app.py <utility_seedvr2_7b_int8_upscale_image.json> <out_dir> <version>
Needs the first-party spark_gif node (node/nodes/spark_gif) mounted into the container."""
import sys
from applib import Graph, to_scale_by

tpl, out_dir, ver = sys.argv[1], sys.argv[2], sys.argv[3]
g = Graph(tpl).flatten(66)
LOAD, SAVE, COMPARE, UNET, SAMPLER, RESIZE, POST, ENC, DEC = 1, 9, 65, 52, 54, 57, 59, 48, 55
g.links = [l for l in g.links if COMPARE not in (l[1], l[3])]
del g.nodes[COMPARE]

ld = g.nodes[LOAD]
ld.update(type="SparkLoadGIF", widgets_values=["", "image"],
          outputs=[{"name": "frames", "type": "IMAGE", "links": []}, {"name": "mask", "type": "MASK", "links": []},
                   {"name": "durations_ms", "type": "STRING", "links": []}, {"name": "loop", "type": "INT", "links": []},
                   {"name": "frame_count", "type": "INT", "links": []}],
          properties={"Node name for S&R": "SparkLoadGIF"})
sv = g.nodes[SAVE]
sv.update(type="SparkSaveGIF", widgets_values=["gif/clarity"], outputs=[],
          inputs=[{"name": "images", "type": "IMAGE", "link": None},
                  {"name": "durations_ms", "type": "STRING", "link": None},
                  {"name": "loop", "type": "INT", "link": None}],
          properties={"Node name for S&R": "SparkSaveGIF"})
g.link(LOAD, 2, SAVE, 1, "STRING")
g.link(LOAD, 3, SAVE, 2, "INT")

g.widget(UNET, 0, "seedvr2_7b_fp16.safetensors")
g.widget(RESIZE, 1, 2)
to_scale_by(g.nodes[RESIZE], g.links)        # static widget -> the App Mode label sticks
g.widget(POST, 0, "lab")
g.widget(SAMPLER, 1, "randomize")
for n in (ENC, DEC):                       # video tiling settings from the bundled SeedVR2 video template
    g.nodes[n]["widgets_values"] = [512, 128, 64, 8]

# v2: optional mask painted once on a still; outside the paint the original frames are kept (just enlarged).
JOIN = 50
src = [l for l in g.links if l[3] == SAVE and l[4] == 0][0]
g.unlink_target(SAVE, 0)
x, y = g.nodes[SAVE]["pos"]
# core LoadImage (App Mode gives only core loaders a preview + Mask Editor button) -> SparkMaskGate
mload = g.add("LoadImage", outputs=[("IMAGE", "IMAGE"), ("MASK", "MASK")], widgets=["no-mask.png", "image"],
              pos=(x - 1300, y + 300), title="Mask (optional)")
om = g.add("SparkMaskGate", inputs=[("image", "IMAGE", None, None), ("mask", "MASK", None, None)],
           outputs=[("keep_original", "MASK"), ("has_mask", "BOOLEAN")], pos=(x - 1000, y + 300))
g.link(mload, 0, om, 0, "IMAGE")
g.link(mload, 1, om, 1, "MASK")
m2i = g.add("MaskToImage", inputs=[("mask", "MASK", None, None)], outputs=[("IMAGE", "IMAGE")], pos=(x - 700, y + 300))
blur = g.add("ImageBlur", inputs=[("image", "IMAGE", None, None)], outputs=[("IMAGE", "IMAGE")],
             widgets=[9, 3.0], pos=(x - 700, y + 400))
i2m = g.add("ImageToMask", inputs=[("image", "IMAGE", None, None)], outputs=[("MASK", "MASK")],
            widgets=["red"], pos=(x - 700, y + 500))
comp = g.add("ImageCompositeMasked", inputs=[("destination", "IMAGE", None, None), ("source", "IMAGE", None, None),
                                             ("mask", "MASK", None, None)],
             outputs=[("IMAGE", "IMAGE")], widgets=[0, 0, True], pos=(x - 350, y))
g.link(om, 0, m2i, 0, "MASK")
g.link(m2i, 0, blur, 0, "IMAGE")
g.link(blur, 0, i2m, 0, "IMAGE")
g.link(src[1], src[2], comp, 0, "IMAGE")   # processed frames
g.link(JOIN, 0, comp, 1, "IMAGE")          # original frames (RGBA, same channel count), resized to fit
g.link(i2m, 0, comp, 2, "MASK")
g.link(comp, 0, SAVE, 0, "IMAGE")
g.label_widget(mload, "image", "Area to enhance (optional): pick the GIF, paint it", "COMBO")
g.label_widget(SAMPLER, "seed", "Seed", "INT")
g.label_widget(LOAD, "image", "Animated GIF", "COMBO")
g.label_widget(RESIZE, "scale_by", "Upscale factor", "FLOAT")
g.label_widget(POST, "color_correction_method", "Colour match", "COMBO")
g.save(f"{out_dir}/GIF Clarity v{ver}.json",
       app_inputs=[(LOAD, "image"), (mload, "image"), (RESIZE, "scale_by"), (POST, "color_correction_method"),
                   (SAMPLER, "seed")],
       app_outputs=[SAVE])
