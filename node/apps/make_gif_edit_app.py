"""Build "GIF Edit by text vN" and "GIF Edit by painted area vN" from ComfyUI's bundled Wan 2.1 VACE inpainting
template. usage: make_gif_edit_app.py <video_wan_vace_inpainting.json> <out_dir> <version>

by text   : SAM 3.1 finds "what to change" on every frame (follows moving objects) -> Wan VACE repaints it.
by painted: one painted still (SparkOptionalMask) masks every frame; "(none)" = repaint whole frames.
Both: GIF frames in with timings (spark_gif), Wan size grid + 4n+1 padding (SparkPrepFrames), edit blended back onto
the ORIGINAL frames at original size through a feathered mask (SparkFinishFrames), GIF out with original timings.
Fast mode uses the Apache-2.0 lightx2v step-distill LoRA (the template's CausVid LoRA is CC-BY-NC, rejected)."""
import sys
from applib import Graph

tpl, out_dir, ver = sys.argv[1], sys.argv[2], sys.argv[3]
VACE_SG, SAM_SG = 306, 268
RESIZE, DECODE, GROW, VACE, SAMPLER, LORA, FAST_STEPS, FAST, POS, SAM_TEXT = 293, 296, 269, 281, 288, 272, 273, 300, 280, 237
DROP = [209, 162, 69, 298, 267, 289, 290, 291, 292, 297, 308, 310, 312]   # template I/O, resize, previews, orphan 308


def build(variant):
    g = Graph(tpl).flatten(VACE_SG).flatten(SAM_SG)
    x, y = g.nodes[DECODE]["pos"]
    load = g.add("SparkLoadGIF", outputs=[("frames", "IMAGE"), ("mask", "MASK"), ("durations_ms", "STRING"),
                                          ("loop", "INT"), ("frame_count", "INT")],
                 widgets=["", "image"], pos=(x - 2600, y - 400))
    prep = g.add("SparkPrepFrames", inputs=[("frames", "IMAGE", None, None), ("keep_original", "MASK", None, None),
                                            ("has_mask", "BOOLEAN", None, None)],
                 outputs=[("frames", "IMAGE"), ("edit_mask", "MASK"), ("width", "INT"), ("height", "INT"),
                          ("length", "INT")], widgets=[480], pos=(x - 2200, y - 400))
    fin = g.add("SparkFinishFrames", inputs=[("edited", "IMAGE", None, None), ("original", "IMAGE", None, None),
                                             ("edit_mask", "MASK", None, None), ("count", "INT", None, None),
                                             ("original_alpha", "MASK", None, None)],
                outputs=[("IMAGE", "IMAGE")], widgets=[8], pos=(x + 400, y))
    save = g.add("SparkSaveGIF", inputs=[("images", "IMAGE", None, None), ("durations_ms", "STRING", None, None),
                                         ("loop", "INT", None, None)],
                 widgets=["gif/edited"], pos=(x + 800, y))
    # everything that consumed the template's resized video frames now consumes the prepared GIF frames
    for l in g.links:
        if l[1] == RESIZE and l[2] == 0:
            l[1], l[2] = prep, 0
    g.links = [l for l in g.links if l[1] not in DROP + [RESIZE] and l[3] not in DROP + [RESIZE]]
    for n in DROP + [RESIZE]:
        g.nodes.pop(n, None)
    g.link(load, 0, prep, 0, "IMAGE")
    g.link(DECODE, 0, fin, 0, "IMAGE")
    g.link(load, 0, fin, 1, "IMAGE")
    g.link(GROW, 0, fin, 2, "MASK")
    g.link(load, 4, fin, 3, "INT")
    g.link(load, 1, fin, 4, "MASK")
    g.link(fin, 0, save, 0, "IMAGE")
    g.link(load, 2, save, 1, "STRING")
    g.link(load, 3, save, 2, "INT")
    inputs = [(load, "image")]
    if variant == "painted":
        for n in (75, 236, SAM_TEXT):                       # no SAM: the painted still drives the mask
            g.links = [l for l in g.links if n not in (l[1], l[3])]
            g.nodes.pop(n)
        # core LoadImage (App Mode gives only core loaders a preview + Mask Editor button) -> SparkMaskGate
        mload = g.add("LoadImage", outputs=[("IMAGE", "IMAGE"), ("MASK", "MASK")], widgets=["no-mask.png", "image"],
                      pos=(x - 2900, y), title="Area to change")
        om = g.add("SparkMaskGate", inputs=[("image", "IMAGE", None, None), ("mask", "MASK", None, None)],
                   outputs=[("keep_original", "MASK"), ("has_mask", "BOOLEAN")], pos=(x - 2600, y))
        g.link(mload, 0, om, 0, "IMAGE")
        g.link(mload, 1, om, 1, "MASK")
        g.link(om, 0, prep, 1, "MASK")
        g.link(om, 1, prep, 2, "BOOLEAN")
        g.link(prep, 1, GROW, 0, "MASK")
        g.label_widget(mload, "image", "Area to change: pick the GIF, paint it", "COMBO")
        inputs.append((mload, "image"))
    else:
        g.widget(SAM_TEXT, 0, "")
        g.label_widget(SAM_TEXT, "text", "What to change (the object to select, e.g. 'the coffee cup')", "STRING")
        inputs.append((SAM_TEXT, "text"))
    # template grows the mask 20 px (tuned for 720p): too much at our 480 grid - painted areas should be respected,
    # text selections get a little margin to cover edges SAM misses
    g.widget(GROW, 0, 6 if variant == "painted" else 12)
    g.widget(LORA, 0, "Wan21_T2V_14B_lightx2v_cfg_step_distill_lora_rank64.safetensors")
    g.widget(LORA, 1, 1.0)
    g.widget(FAST_STEPS, 0, 4)
    g.widget(FAST, 0, True)
    g.widget(POS, 0, "")
    g.widget(SAMPLER, 1, "randomize")
    g.label_widget(load, "image", "Animated GIF", "COMBO")
    g.label_widget(POS, "text", "Describe the result (the whole scene, as it should look)", "STRING")
    g.label_widget(FAST, "value", "Fast mode (4 steps)", "BOOLEAN")
    g.label_widget(SAMPLER, "seed", "Seed", "INT")
    name = {"text": "GIF Edit by text", "painted": "GIF Edit by painted area"}[variant]
    g.save(f"{out_dir}/{name} v{ver}.json", app_inputs=inputs + [(POS, "text"), (FAST, "value"), (SAMPLER, "seed")],
           app_outputs=[save])


build("text")
build("painted")
