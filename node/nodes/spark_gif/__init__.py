"""spark_gif — load and save animated GIFs with their real per-frame timing and loop count.

First-party node for spark-studio (ComfyUI core has no GIF writer, and LoadImage drops frame timings).
Pillow only; writes no metadata; reads/writes only ComfyUI's input/output dirs (RAM tmpfs in the studio).
"""
import hashlib
import json
import os

import numpy as np
import torch
from PIL import Image, ImageSequence

import folder_paths

ANIM_EXT = (".gif", ".webp", ".png", ".apng")


class SparkLoadGIF:
    @classmethod
    def INPUT_TYPES(cls):
        d = folder_paths.get_input_directory()
        files = sorted(f for f in os.listdir(d)
                       if os.path.isfile(os.path.join(d, f)) and f.lower().endswith(ANIM_EXT))
        return {"required": {"image": (files, {"image_upload": True})}}

    RETURN_TYPES = ("IMAGE", "MASK", "STRING", "INT", "INT")
    RETURN_NAMES = ("frames", "mask", "durations_ms", "loop", "frame_count")
    FUNCTION = "load"
    CATEGORY = "spark"

    def load(self, image):
        img = Image.open(folder_paths.get_annotated_filepath(image))
        frames, masks, durs, size = [], [], [], None
        for f in ImageSequence.Iterator(img):  # Pillow composites GIF frames per their disposal method
            durs.append(int(f.info.get("duration") or img.info.get("duration") or 100))
            rgba = f.convert("RGBA")
            size = size or rgba.size
            if rgba.size != size:
                rgba = rgba.resize(size, Image.LANCZOS)
            a = np.asarray(rgba).astype(np.float32) / 255.0
            frames.append(torch.from_numpy(a[..., :3].copy()))
            masks.append(torch.from_numpy(1.0 - a[..., 3]))  # ComfyUI mask convention: 1 = transparent
        loop = int(img.info.get("loop", 0) or 0)
        return (torch.stack(frames), torch.stack(masks), json.dumps(durs), loop, len(frames))

    @classmethod
    def IS_CHANGED(cls, image):
        with open(folder_paths.get_annotated_filepath(image), "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()

    @classmethod
    def VALIDATE_INPUTS(cls, image):
        if not image or not folder_paths.exists_annotated_filepath(image):
            return f"Animated image not found: {image!r} (upload a GIF first)"
        return True


class SparkSaveGIF:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"images": ("IMAGE",),
                             "filename_prefix": ("STRING", {"default": "gif/clarity"})},
                "optional": {"durations_ms": ("STRING", {"forceInput": True}),
                             "loop": ("INT", {"forceInput": True})}}

    RETURN_TYPES = ()
    FUNCTION = "save"
    OUTPUT_NODE = True
    CATEGORY = "spark"

    def save(self, images, filename_prefix, durations_ms=None, loop=0):
        n = images.shape[0]
        durs = json.loads(durations_ms) if durations_ms else [100] * n
        durs = (durs + [durs[-1]] * n)[:n] if durs else [100] * n
        out_dir = folder_paths.get_output_directory()
        folder, name, counter, subfolder, _ = folder_paths.get_save_image_path(
            filename_prefix, out_dir, images.shape[2], images.shape[1])
        frames = []
        for t in images:
            arr = (t.cpu().numpy() * 255.0).clip(0, 255).astype(np.uint8)
            im = Image.fromarray(arr)  # RGB, or RGBA when the pipeline kept alpha
            if im.mode == "RGBA" and arr[..., 3].min() < 128:
                frames.append(im)      # Pillow maps alpha to a transparent palette index
            else:
                frames.append(im.convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT,
                                                         dither=Image.Dither.FLOYDSTEINBERG))
        file = f"{name}_{counter:05}_.gif"
        frames[0].save(os.path.join(folder, file), save_all=True, append_images=frames[1:],
                       duration=durs, loop=int(loop or 0), disposal=2, optimize=False)
        return {"ui": {"images": [{"filename": file, "subfolder": subfolder, "type": "output"}],
                       "animated": (True,)}}


NODE_CLASS_MAPPINGS = {"SparkLoadGIF": SparkLoadGIF, "SparkSaveGIF": SparkSaveGIF}
NODE_DISPLAY_NAME_MAPPINGS = {"SparkLoadGIF": "Load GIF (spark)", "SparkSaveGIF": "Save GIF (spark)"}


IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")


class SparkOptionalMask:
    """Optional painted mask from a still image (Mask Editor convention: painted pixels have alpha 0).
    Outputs `keep_original` (1 where the original should be kept = outside the paint). "(none)" -> all zeros,
    so a composite driven by it keeps the processed result everywhere."""

    @classmethod
    def INPUT_TYPES(cls):
        d = folder_paths.get_input_directory()
        files = sorted(f for f in os.listdir(d)
                       if os.path.isfile(os.path.join(d, f)) and f.lower().endswith(IMG_EXT))
        return {"required": {"mask_image": (["(none)"] + files, {"image_upload": True})}}

    RETURN_TYPES = ("MASK", "BOOLEAN")
    RETURN_NAMES = ("keep_original", "has_mask")
    FUNCTION = "run"
    CATEGORY = "spark"

    def run(self, mask_image):
        if not mask_image or mask_image == "(none)":
            return (torch.zeros((1, 64, 64)), False)
        im = Image.open(folder_paths.get_annotated_filepath(mask_image))
        if "A" not in im.getbands() and "transparency" not in im.info:
            return (torch.zeros((1, 64, 64)), False)    # nothing painted
        a = np.asarray(im.convert("RGBA"))[..., 3].astype(np.float32) / 255.0
        if not (a < 0.5).any():
            return (torch.zeros((1, 64, 64)), False)    # image chosen but nothing painted: process everything
        return (torch.from_numpy(a)[None], True)       # alpha 1 (unpainted) = keep original

    @classmethod
    def IS_CHANGED(cls, mask_image):
        if not mask_image or mask_image == "(none)":
            return "none"
        with open(folder_paths.get_annotated_filepath(mask_image), "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()

    @classmethod
    def VALIDATE_INPUTS(cls, mask_image):
        if not mask_image or mask_image == "(none)" or folder_paths.exists_annotated_filepath(mask_image):
            return True
        return f"Mask image not found: {mask_image!r}"


NODE_CLASS_MAPPINGS["SparkOptionalMask"] = SparkOptionalMask
NODE_DISPLAY_NAME_MAPPINGS["SparkOptionalMask"] = "Optional mask (spark)"


class SparkMaskGate:
    """Turns a core LoadImage (IMAGE, MASK) into an optional keep-mask. App Mode only gives core loaders an image
    preview + Mask Editor button, so the apps paint on a LoadImage and gate it here.
    LoadImage MASK = 1 - alpha, i.e. 1 where painted. Returns keep_original = 1 outside the paint.
    Not painted -> (zeros, False): the placeholder no-mask.png, an opaque still, or the animated GIF itself picked
    without painting (LoadImage returns >1 frame for an animation; its transparency must not count as paint)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",), "mask": ("MASK",)}}

    RETURN_TYPES = ("MASK", "BOOLEAN")
    RETURN_NAMES = ("keep_original", "has_mask")
    FUNCTION = "run"
    CATEGORY = "spark"

    def run(self, image, mask):
        none = (torch.zeros((1, 64, 64)), False)
        if image.shape[0] > 1:
            return none
        m = mask[:1].float()
        if m.dim() == 2:
            m = m[None]
        if not (m > 0.5).any():
            return none
        return (1.0 - m, True)


NODE_CLASS_MAPPINGS["SparkMaskGate"] = SparkMaskGate
NODE_DISPLAY_NAME_MAPPINGS["SparkMaskGate"] = "Painted mask gate (spark)"


def _resize(x, h, w):
    """x: [B,H,W,C] or [B,H,W] float -> resized with antialiased bilinear."""
    import torch.nn.functional as F
    sq = x.dim() == 3
    t = (x[..., None] if sq else x).movedim(-1, 1)
    t = F.interpolate(t, size=(h, w), mode="bilinear", align_corners=False, antialias=True)
    t = t.movedim(1, -1)
    return t[..., 0] if sq else t


class SparkPrepFrames:
    """Prepare GIF frames for Wan: shorter side -> `short_side`, both sides rounded to multiples of 16, frame count
    padded to 4n+1 by repeating the last frame. Optional static keep-mask (SparkMaskGate) becomes a per-frame
    edit mask (1 = edit); without one the whole frame is editable."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"frames": ("IMAGE",),
                             "short_side": ("INT", {"default": 480, "min": 256, "max": 1024, "step": 16})},
                "optional": {"keep_original": ("MASK",), "has_mask": ("BOOLEAN", {"forceInput": True})}}

    RETURN_TYPES = ("IMAGE", "MASK", "INT", "INT", "INT")
    RETURN_NAMES = ("frames", "edit_mask", "width", "height", "length")
    FUNCTION = "prep"
    CATEGORY = "spark"

    def prep(self, frames, short_side, keep_original=None, has_mask=False):
        n, h, w, _ = frames.shape
        s = short_side / min(h, w)
        nh, nw = max(16, round(h * s / 16) * 16), max(16, round(w * s / 16) * 16)
        f = _resize(frames, nh, nw).clamp(0, 1)
        length = ((n - 1 + 3) // 4) * 4 + 1
        if length > n:
            f = torch.cat([f, f[-1:].repeat(length - n, 1, 1, 1)], 0)
        if keep_original is not None and has_mask:
            m = 1.0 - _resize(keep_original[:1].float(), nh, nw).clamp(0, 1)
            m = (m > 0.5).float().repeat(length, 1, 1)
        else:
            m = torch.ones((length, nh, nw))
        return (f, m, nw, nh, length)


class SparkFinishFrames:
    """Blend edited frames back onto the ORIGINAL frames at original size: trim padding, resize, feather the edit
    mask, composite (untouched pixels stay original), keep GIF transparency."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"edited": ("IMAGE",), "original": ("IMAGE",), "edit_mask": ("MASK",),
                             "count": ("INT", {"forceInput": True}),
                             "feather": ("INT", {"default": 8, "min": 0, "max": 64})},
                "optional": {"original_alpha": ("MASK",)}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "finish"
    CATEGORY = "spark"

    def finish(self, edited, original, edit_mask, count, feather, original_alpha=None):
        from torchvision.transforms.functional import gaussian_blur
        n, h, w, _ = original.shape
        count = min(count, n)
        e = edited[:count]
        if e.shape[0] < count:
            e = torch.cat([e, e[-1:].repeat(count - e.shape[0], 1, 1, 1)], 0)
        m = edit_mask[:count]
        if m.shape[0] < count:
            m = torch.cat([m, m[-1:].repeat(count - m.shape[0], 1, 1)], 0)
        e = _resize(e.float(), h, w).clamp(0, 1)
        m = _resize(m.float(), h, w).clamp(0, 1)
        if feather > 0:
            k = feather * 2 + 1
            m = gaussian_blur(m[:, None], [k, k], [feather / 2.0, feather / 2.0])[:, 0]
        o = original[:count].float()
        out = o * (1 - m[..., None]) + e[..., :3] * m[..., None]
        if original_alpha is not None and (original_alpha[:count] > 0.5).any():
            out = torch.cat([out, (1.0 - original_alpha[:count].float())[..., None]], -1)
        return (out.clamp(0, 1),)


NODE_CLASS_MAPPINGS.update(SparkPrepFrames=SparkPrepFrames, SparkFinishFrames=SparkFinishFrames)
NODE_DISPLAY_NAME_MAPPINGS.update(SparkPrepFrames="Prep frames for Wan (spark)",
                                  SparkFinishFrames="Blend edited frames onto original (spark)")


class SparkPadEdges:
    """Extend the canvas by repeating the edge pixels, blurred (not flat grey) and return the outpaint mask (1 = new area,
    feathered into the photo like core ImagePadForOutpaint). Tested 2026-10-16 on Qwen-Image-Edit-2511: flat grey
    above a cropped photo was kept as a grey band (or filled with a stray copy of the head); edge-repeated pixels read
    as background/body to continue, so the masked fill pass turns them into scene. Deterministic (the pose editor's
    "same photo?" key hashes this output)."""

    @classmethod
    def INPUT_TYPES(cls):
        i = {"default": 0, "min": 0, "max": 4096, "step": 8}
        return {"required": {"image": ("IMAGE",), "left": ("INT", i), "top": ("INT", i), "right": ("INT", i),
                             "bottom": ("INT", i), "feathering": ("INT", {"default": 24, "min": 0, "max": 512})}}

    RETURN_TYPES = ("IMAGE", "MASK")
    FUNCTION = "pad"
    CATEGORY = "spark"

    def pad(self, image, left, top, right, bottom, feathering):
        import math
        import torch.nn.functional as F
        from torchvision.transforms.functional import gaussian_blur
        b, h, w, c = image.shape
        if not (left or top or right or bottom):
            # Nothing to extend (every Pose by Skeleton run by default): pass the photo through. Same result as the
            # padded path below with zero padding, minus a full-photo blur that never reached the output
            # (2026-10-24: that blur took 17.8 GB at 512 px, >40 GB at 1024 px; earlyoom killed ComfyUI).
            return (image, torch.zeros((1, h, w), dtype=torch.float32))
        H, W = h + top + bottom, w + left + right
        rep = F.pad(image.movedim(-1, 1), (left, right, top, bottom), mode="replicate")
        # Blur the repeated pixels so they read as "colour continues here" without streak structure: sharp streaks
        # of a forearm cut by the crop became sleeve-like artifacts in the fill (2026-10-16).
        # Blur strength unchanged (sigma r/1.5 px at full size), but computed on a copy shrunk by ~r/4 and scaled back
        # up: a full-size CPU convolution with a 131 px kernel needs tens of GB (2026-10-24). The result is a
        # smooth colour wash either way, so the cheap version looks the same.
        r = int(min(64, max(h, w) // 8)) | 1
        f = max(1, r // 4)
        small = F.interpolate(rep, size=(max(1, H // f), max(1, W // f)), mode="area")
        sig = r / 1.5 / f
        k = 2 * math.ceil(3 * sig) + 1
        k = min(k, 2 * (min(small.shape[-2:]) // 2) - 1) if min(small.shape[-2:]) > 2 else 1  # reflect pad < size
        soft = gaussian_blur(small, [k, k], [sig, sig]) if k > 1 else small
        soft = F.interpolate(soft, size=(H, W), mode="bilinear", align_corners=False)
        hard = torch.ones((1, 1, H, W), dtype=rep.dtype)
        hard[..., top:top + h, left:left + w] = 0
        out = (rep * (1 - hard) + soft * hard).movedim(1, -1)
        mask = torch.ones((h + top + bottom, w + left + right), dtype=torch.float32)
        inner = torch.zeros((h, w), dtype=torch.float32)
        if feathering > 0 and feathering * 2 < h and feathering * 2 < w:
            ii = torch.arange(h, dtype=torch.float32)[:, None].expand(h, w)
            jj = torch.arange(w, dtype=torch.float32)[None, :].expand(h, w)
            big = float(max(h, w))
            d = torch.stack([ii if top else torch.full_like(ii, big), (h - ii) if bottom else torch.full_like(ii, big),
                             jj if left else torch.full_like(jj, big), (w - jj) if right else torch.full_like(jj, big)]).amin(0)
            v = ((feathering - d) / feathering).clamp(min=0)
            inner = v * v
        mask[top:top + h, left:left + w] = inner
        return (out, mask[None])


NODE_CLASS_MAPPINGS["SparkPadEdges"] = SparkPadEdges
NODE_DISPLAY_NAME_MAPPINGS["SparkPadEdges"] = "Extend canvas by repeating edges (spark)"
