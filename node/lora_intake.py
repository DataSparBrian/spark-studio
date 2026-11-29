#!/usr/bin/env python3
"""LoRA intake for spark-studio: nothing reaches disk until it is sanitized.

  lora_intake.py add  SOURCE --license SPDX [--lane commercial|lab] [--note TEXT]
  lora_intake.py sync [--lane commercial|lab]      (deploy: re-fetch + re-sanitize + verify every lock entry)
  lora_intake.py check FILE                       (print metadata keys; exit 1 if any preview/thumbnail metadata)

SOURCE: hf:OWNER/REPO@REVISION:PATH/IN/REPO   |   https://...   |   file:/abs/path (local; not re-fetchable)
Steps for add: download into RAM (/dev/shm) -> rewrite the safetensors header keeping only tensor entries and
{"format":"pt"} (drops modelspec.thumbnail, kohya tag lists, titles, everything) -> licence gate (commercial lane
rejects non-commercial/unknown licences unless --license names a permitted one) -> neutral name lora-NNNN ->
copy to models/loras (or models-lab/loras) -> append to loras.lock (repo) with the sanitized file's sha256.
"""
import argparse, hashlib, json, os, shutil, struct, subprocess, sys, tempfile, urllib.parse, urllib.request

HOME = os.path.expanduser("~")
STATE = os.environ.get("SPARK_STUDIO_STATE", os.path.join(HOME, "studio"))          # overridable for tests
LOCK = os.environ.get("SPARK_LORA_LOCK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "loras.lock"))
COMMERCIAL_OK = {"apache-2.0", "mit", "bsd-2-clause", "bsd-3-clause", "cc0-1.0", "cc-by-4.0", "cc-by-sa-4.0",
                 "openrail", "openrail++", "creativeml-openrail-m"}
PREVIEW_HINTS = ("thumbnail", "preview", "image", "sample", "tag_frequency", "dataset_dirs", "title", "description")


def read_header(path):
    with open(path, "rb") as fh:
        n = struct.unpack("<Q", fh.read(8))[0]
        return n, json.loads(fh.read(n))


def sanitize(src, dst):
    """Rewrite header with tensor entries only; tensor offsets are relative to the data section, so they stay valid."""
    n, hdr = read_header(src)
    meta = hdr.pop("__metadata__", {}) or {}
    hdr["__metadata__"] = {"format": "pt"}
    blob = json.dumps(hdr, separators=(",", ":"), sort_keys=True).encode()
    blob += b" " * (-len(blob) % 8)
    with open(src, "rb") as fi, open(dst, "wb") as fo:
        fo.write(struct.pack("<Q", len(blob)) + blob)
        fi.seek(8 + n)
        shutil.copyfileobj(fi, fo, 16 << 20)
    return sorted(meta)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(16 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(source, workdir):
    out = os.path.join(workdir, "download.safetensors")
    if source.startswith("file:"):
        shutil.copyfile(source[5:], out)
        return out, None
    if source.startswith("hf:"):
        repo, rest = source[3:].split("@", 1)
        rev, path = rest.split(":", 1)
        url = f"https://huggingface.co/{repo}/resolve/{rev}/{urllib.parse.quote(path)}"   # names may hold spaces
        api = json.load(urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}"))
        lic = (api.get("cardData") or {}).get("license")
    elif source.startswith("https://"):
        url, lic = source, None
    else:
        sys.exit(f"unsupported source: {source}")
    subprocess.run(["curl", "-sSfL", "-o", out, url], check=True)
    return out, lic


def gate(lane, declared, detected):
    lic = (declared or "").lower()
    if detected and detected.lower() != lic:
        print(f"note: source declares licence {detected!r}; you declared {declared!r}")
        if lane == "commercial" and detected.lower() not in COMMERCIAL_OK:
            sys.exit(f"REJECTED for commercial lane: source licence {detected!r} is not commercially permitted")
    if lane == "commercial" and lic not in COMMERCIAL_OK:
        sys.exit(f"REJECTED for commercial lane: licence {declared!r} not in {sorted(COMMERCIAL_OK)}")


def models_dir(lane):
    d = os.path.join(STATE, "models" if lane == "commercial" else "models-lab", "loras")
    os.makedirs(d, exist_ok=True)
    return d


def lock_entries():
    if not os.path.exists(LOCK):
        return []
    rows = []
    for line in open(LOCK):
        if line.strip() and not line.startswith("#"):
            rows.append(line.rstrip("\n").split("\t"))
    return rows  # name, lane, licence, sha256, source, note


def next_name():
    used = {r[0] for r in lock_entries()}
    i = 1
    while f"lora-{i:04d}.safetensors" in used:
        i += 1
    return f"lora-{i:04d}.safetensors"


def intake(source, lic, lane, name=None, expect_sha=None, note=""):
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="spark-intake-") as work:   # RAM only
        raw, detected = fetch(source, work)
        gate(lane, lic, detected)
        clean = os.path.join(work, "clean.safetensors")
        dropped = sanitize(raw, clean)
        digest = sha256(clean)
        if expect_sha and digest != expect_sha:
            sys.exit(f"sha256 mismatch for {name}: got {digest}, lock says {expect_sha}")
        name = name or next_name()
        dst = os.path.join(models_dir(lane), name)
        shutil.copyfile(clean, dst + ".part")
        os.replace(dst + ".part", dst)
    print(f"ok {name} ({lane}, {lic}) dropped metadata keys: {dropped or 'none'}")
    return name, digest


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("source"); a.add_argument("--license", required=True)
    a.add_argument("--lane", choices=["commercial", "lab"], default="commercial"); a.add_argument("--note", default="")
    s = sub.add_parser("sync"); s.add_argument("--lane", choices=["commercial", "lab", "all"], default="all")
    c = sub.add_parser("check"); c.add_argument("file")
    args = ap.parse_args()
    if args.cmd == "check":
        _, hdr = read_header(args.file)
        keys = sorted((hdr.get("__metadata__") or {}))
        bad = [k for k in keys if any(h in k.lower() for h in PREVIEW_HINTS)]
        print("metadata keys:", keys or "none")
        sys.exit(1 if bad else 0)
    if args.cmd == "add":
        name, digest = intake(args.source, args.license, args.lane, note=args.note)
        new = not os.path.exists(LOCK)
        with open(LOCK, "a") as fh:
            if new:
                fh.write("# name\tlane\tlicence\tsha256 (sanitized)\tsource\tnote\n")
            fh.write("\t".join([name, args.lane, args.license, digest, args.source, args.note.replace("\t", " ")]) + "\n")
        print(f"recorded in {LOCK} - keep a copy with your node settings (or in your repo)")
        return
    for name, lane, lic, digest, source, *_ in lock_entries():
        if args.lane not in ("all", lane):
            continue
        dst = os.path.join(models_dir(lane), name)
        if os.path.exists(dst) and sha256(dst) == digest:
            print(f"have  {name}")
        elif source.startswith("file:") and not os.path.exists(source[5:]):
            print(f"MISSING {name}: local source {source} not available - re-add it by hand")
        else:
            intake(source, lic, lane, name=name, expect_sha=digest)


if __name__ == "__main__":
    main()
