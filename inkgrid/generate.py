"""Generate independent bank handwriting samples and assemble exact 3x3 grids."""

import argparse
import base64
import csv
import hashlib
import io
import json
import os
import random
import re
import urllib.request
from pathlib import Path

from PIL import Image, ImageOps

if __package__:
    from .render import render
else:
    from render import render

SCENES = [
    "neat blue ballpoint on white paper in daylight",
    "small cramped black pen on ruled notebook under warm artificial light",
    "large messy blue pen on yellow sticky note in direct sunlight",
    "bold irregular black marker on cardboard in fluorescent light",
    "shaky faint pencil on crumpled paper in dim side light",
    "slanted hurried red pen on receipt paper with soft shadows",
    "loose uneven black marker on whiteboard under overhead lighting",
    "extremely messy blue pen on textured paper in uneven daylight",
    "compact irregular blue pen on a blank index card under office lighting",
]
PERSIAN = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def normalize(value):
    return "".join(
        str(int(c)) if c.isdecimal() else c for c in value.upper() if not c.isspace() and c != "-"
    )


def read_pairs(path):
    pairs = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            pan, iban = normalize(row["pan"]), normalize(row["iban"])
            if re.fullmatch("[0-9]{24}", iban):
                iban = "IR" + iban
            if re.fullmatch("[0-9]{16}", pan) and re.fullmatch("IR[0-9]{24}", iban):
                pairs.append((pan, iban))
    if not pairs:
        raise ValueError("No complete pan,iban pairs")
    return pairs


def synthetic(rng):
    # Reserved zero prefixes and invalid Luhn / IBAN checksums.
    pan = "0000" + str(rng.randrange(10**12)).zfill(12)
    total = sum(sum(map(int, str(int(c) * (2 - i % 2)))) for i, c in enumerate(pan))
    if total % 10 == 0:
        pan = pan[:-1] + str((int(pan[-1]) + 1) % 10)
    return pan, "IR00" + str(rng.randrange(10**22)).zfill(22)


def grouped(value):
    digits = value.removeprefix("IR")
    return ("IR " if value.startswith("IR") else "") + " ".join(
        digits[i : i + 4] for i in range(0, len(digits), 4)
    )


def remote(prompt, model, size):
    body = json.dumps({"model": model, "prompt": prompt}).encode()
    request = urllib.request.Request(
        "https://openrouter.ai/api/v1/images",
        body,
        {
            "Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"],
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        result = json.load(response)
    raw = base64.b64decode(result["data"][0]["b64_json"].split(",")[-1])
    photo = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
    if photo.width != photo.height:
        raise ValueError("Non-square response. Inspect model settings before retrying.")
    return photo.resize((size, size), Image.Resampling.LANCZOS), result.get("usage", {}).get("cost")


def generate(args, progress=None, cancelled=lambda: False):
    if args.source and args.model:
        raise ValueError("CSV inputs are local only.")
    rng = random.Random(args.seed)
    pairs = read_pairs(args.source) if args.source else []
    rng.shuffle(pairs)
    args.out.mkdir(parents=True, exist_ok=True)
    for grid in range(args.grids):
        folder = args.out / f"grid_{grid:05}"
        folder.mkdir(exist_ok=True)
        composite = Image.new("RGB", (3 * args.size,) * 2)
        records = []
        for i, scene in enumerate(SCENES):
            if cancelled():
                return False
            index = grid * 9 + i
            pan, iban = pairs[index % len(pairs)] if pairs else synthetic(rng)
            kind = ("pan", "iban", "both")[(i + grid) % 3]
            if getattr(args, "kind", "mixed") != "mixed":
                kind = args.kind
            if kind == "pan":
                iban = ""
            if kind == "iban":
                pan = ""
            lines = [grouped(v) for v in (pan, iban) if v]
            angle = round(rng.uniform(-getattr(args, "angle", 15), getattr(args, "angle", 15)), 1)
            seed = rng.getrandbits(32)
            model = args.model[index % len(args.model)] if args.model else "local"
            prompt = (
                f"Single square smartphone photograph, {scene}, camera roll {angle} degrees, "
                f"{rng.choice(['oblique from left', 'overhead', 'oblique from right'])}, "
                f"{rng.choice(['close up', 'medium distance'])}, natural pressure variation, "
                "real ink texture, imperfect human strokes. No typography or other marks. "
                "Keep 10 percent clear margin. Copy exactly in Persian digits left to right, "
                "preserve Latin IR and leading zeros, one line per supplied line.\n"
                + "\n".join(lines).translate(PERSIAN)
            )
            record = {
                "filename": f"{i + 1}.png",
                "pan": pan,
                "iban": iban,
                "kind": kind,
                "scene": scene,
                "seed": seed,
                "angle": angle,
                "model": model,
                "size": args.size,
                "prompt": prompt,
                "status": "unverified",
            }
            path = folder / record["filename"]
            meta = path.with_suffix(".json")
            if meta.exists():
                saved = json.loads(meta.read_text())
                if any(saved[k] != v for k, v in record.items()):
                    raise ValueError("Plan changed. Choose a new --out directory.")
                if hashlib.sha256(path.read_bytes()).hexdigest() != saved["sha256"]:
                    raise ValueError(f"Changed sample {path}")
                photo = Image.open(path).convert("RGB")
            else:
                cost = None
                if args.model:
                    photo, cost = remote(prompt, model, args.size)
                else:
                    photo = Image.fromarray(render(lines, i, seed, args.size, angle))
                photo.save(path)
                record.update(cost_usd=cost, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                meta.write_text(json.dumps(record, ensure_ascii=False, indent=2))
            composite.paste(photo, (i % 3 * args.size, i // 3 * args.size))
            records.append([path.name, pan, iban, "unverified"])
            if progress:
                progress(index + 1)
        composite.save(folder / "grid.png")
        with (folder / "expected.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["filename", "pan", "iban", "status"])
            writer.writerows(records)
        if not progress:
            print(folder / "grid.png")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--source", type=Path, help="Local CSV with pan,iban columns. Local rendering only."
    )
    mode.add_argument(
        "--model",
        action="append",
        help="Paid OpenRouter model. Synthetic inputs only. Repeat to rotate.",
    )
    parser.add_argument("--out", type=Path, default=Path("results/handwritten_bank"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--grids", type=int, default=1)
    parser.add_argument("--size", type=int, default=768)
    parser.add_argument("--kind", choices=["mixed", "pan", "iban", "both"], default="mixed")
    args = parser.parse_args()
    if args.grids < 1 or args.size < 256:
        parser.error("Require --grids >= 1 and --size >= 256")
    generate(args)
