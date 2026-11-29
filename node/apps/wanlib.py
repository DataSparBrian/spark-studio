"""Shared pieces for the Wan 2.2 LAB video apps (Photo to Video, Text to Video).
Both bundled Wan 2.2 14B templates have the same shape: high/low-noise UNETLoaders -> 4-step LoRA ->
ComfySwitchNode "Switch (high/low noise model)" (Fast toggle) -> ModelSamplingSD3 -> KSamplerAdvanced x2 ->
VAEDecode -> CreateVideo."""
from applib import Graph, to_scale_by, LAB_VIDEO_LORAS, LAB_VIDEO_LORA_LABEL


def add_lora_pair(g, sw_high, sw_low, loras, label, pos):
    """Insert a LoraLoaderModelOnly after each expert's model switch (so it applies in Fast and Quality), both driven by
    one PrimitiveFloat (default 0 = off). Returns the primitive's id (its "value" is the App Mode input)."""
    x, y = pos
    cs = g.add("PrimitiveFloat", outputs=[("FLOAT", "FLOAT")], widgets=[0.0], pos=(x, y), title=label.split(" (")[0])
    for sw, lora in ((sw_high, loras[0]), (sw_low, loras[1])):
        sx, sy = g.nodes[sw]["pos"]
        lo = g.add("LoraLoaderModelOnly", inputs=[("model", "MODEL", None, None),
                                                 ("strength_model", "FLOAT", "strength_model", None)],
                   outputs=[("MODEL", "MODEL")], widgets=[lora, 0.0], pos=(sx + 300, sy))
        for l in g.links:
            if l[1] == sw and l[2] == 0:
                l[1] = lo
        g.link(sw, 0, lo, 0, "MODEL")
        g.link(cs, 0, lo, 1, "FLOAT")
    g.label_widget(cs, "value", label, "FLOAT")
    return cs


def add_seedvr2_upscale(g, sv_tpl, dec, create, switch_like, pos, default_scale=1.5):
    """Splice SeedVR2 7B fp16 (bundled image template, run on the frame batch as one video - same settings as GIF
    Clarity) between VAEDecode `dec` and CreateVideo `create`, behind a lazy ComfySwitchNode so "off" skips it.
    `switch_like`: an existing ComfySwitchNode id to clone. Returns (upscale_toggle_id, scale_node_id)."""
    s = Graph(sv_tpl).flatten(66)
    S_LOAD, S_SAVE, S_COMPARE, S_JOIN = 1, 9, 65, 50
    S_UNET, S_SAMPLER, S_RESIZE, S_POST, S_ENC, S_DEC = 52, 54, 57, 59, 48, 55
    s.drop(S_LOAD, S_SAVE, S_COMPARE, S_JOIN)       # RGB frames: no alpha join needed
    s.widget(S_UNET, 0, "seedvr2_7b_fp16.safetensors")
    s.widget(S_RESIZE, 1, default_scale)            # 1.5 = ~1080p from Wan's ~0.9 MP; 2 = ~1440p at ~2x SeedVR2 time
    to_scale_by(s.nodes[S_RESIZE], s.links)          # static widget -> the App Mode label sticks
    s.widget(S_POST, 0, "lab")
    s.widget(S_SAMPLER, 1, "randomize")
    for n in (S_ENC, S_DEC):
        s.nodes[n]["widgets_values"] = [512, 128, 64, 8]
    ids = g.merge(s)

    x, y = pos
    up = g.add("PrimitiveBoolean", inputs=[], outputs=[("BOOLEAN", "BOOLEAN")], widgets=[True], pos=(x, y),
               title="Upscale with SeedVR2")
    sw = g.clone(switch_like, dy=300)
    n = g.nodes[sw]
    n["title"] = "Switch (Upscale)"
    n["widgets_values"] = [True]
    for e in n["inputs"]:
        if e["name"] in ("on_false", "on_true"):
            e["type"] = "IMAGE"
    n["outputs"][0]["type"] = "IMAGE"
    sw_in = [e["name"] for e in n["inputs"]]
    g.unlink_target(create, 0)
    g.link(dec, 0, ids[S_RESIZE], 0, "IMAGE")
    g.link(dec, 0, sw, sw_in.index("on_false"), "IMAGE")
    g.link(ids[S_POST], 0, sw, sw_in.index("on_true"), "IMAGE")
    g.link(up, 0, sw, sw_in.index("switch"), "BOOLEAN")
    g.link(sw, 0, create, 0, "IMAGE")
    g.label_widget(up, "value", "Upscale with SeedVR2 (off = 720p class)", "BOOLEAN")
    g.label_widget(ids[S_RESIZE], "scale_by", "Upscale factor: 1.5 = ~1080p, 2 = ~1440p", "FLOAT")
    return up, ids[S_RESIZE]
