"""Shared pieces for the LTX-2.5 LAB video apps (Photo to Video LTX, Text to Video LTX).
Both bundled LTX-2.5 templates (one subgraph each) render at half size, then LTX's own x2 latent upscaler brings the
video to full size (two-stage distilled path). Node ids below are the same in the i2v and t2v templates.
Licence: LTX-2.x Community License + the Lightricks Acceptable Use Policy it pulls in (no sexually explicit output).
Gated HF repo: deploy needs ~/.cache/huggingface/token on each node."""

WIDTH, HEIGHT, PROMPT, DURATION, NOISE1, SAVE_LABEL_DEFAULT = 372, 360, 376, 362, 339, None
PE = [393, 380, 383, 382, 381]        # prompt enhancer: gemma4 e2b loader, generator, toggle, switch, preview
ENC_POS, AUDIO_DEC, CREATE = 364, 358, 370


def strip_enhancer_and_audio(g):
    """Remove the prompt-enhancer LLM path (one less 5 GB model; the prompt is used as typed) and the audio decode
    (the AV model still samples an audio latent, but nothing is decoded or muxed -> silent mp4)."""
    g.drop(*PE, AUDIO_DEC)
    g.link(PROMPT, 0, ENC_POS, 1, "STRING")
    assert [e["name"] for e in g.nodes[CREATE]["inputs"]][1] == "audio"
    assert not any(l[3] == CREATE and l[4] == 1 for l in g.links)


def drive_size(g, src, w_slot=0, h_slot=1):
    """Feed the final width/height (multiples of 64, so the half-size first stage stays divisible by 32) from node
    `src` outputs into the template's Width/Height primitives."""
    for prim, slot in ((WIDTH, w_slot), (HEIGHT, h_slot)):
        g.unlink_target(prim, 0)
        g.link(src, slot, prim, 0, "INT")


def common_labels(g, prompt_label):
    g.widget(PROMPT, 0, "")
    g.widget(DURATION, 0, 5)
    assert g.nodes[NOISE1]["widgets_values"][1] == "randomize"
    g.label_widget(PROMPT, "value", prompt_label, "STRING")
    g.label_widget(DURATION, "value", "Length in seconds (24 fps)", "INT")
    g.label_widget(NOISE1, "noise_seed", "Seed", "INT")


SIZE_LABEL = "Size in megapixels: 0.9 = 720p, 2.1 = 1080p, 3.7 = 1440p"
