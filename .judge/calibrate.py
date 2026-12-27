#!/usr/bin/env python3
"""Show how the picture comparison reacts to known distortions of the reference pictures.

Small moves must pass. Missing halves, empty pages, other pages and other palettes must not.
"""

import io
import sys

from PIL import Image, ImageOps

from browser import FLAT, FOUND, SPEC, likeness


def png(image):
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def main():
    wrong = 0
    names = sorted(p.stem for p in (SPEC / "snapshots").glob("*.png") if "tablet" not in p.stem)
    for name in names:
        original = Image.open(SPEC / "snapshots" / f"{name}.png").convert("RGB")
        phone = name.endswith("phone")
        left, top = (0, 179) if phone else (360, 0)
        paper = original.getpixel((left + 5, top + 5))
        cases = {}
        for d in (3, 6, 10, 17, 30):
            image = original.copy()
            image.paste(original.crop((left, top, original.width, original.height - d)), (left, top + d))
            cases[f"moved down {d}px"] = image, True
        for label, start in (("lower half missing", (top + original.height) // 2), ("empty page", top)):
            image = original.copy()
            image.paste(paper, (left, start, original.width, original.height))
            cases[label] = image, False
        other = next(n for n in names if n.split("-")[0] != name.split("-")[0] and n.split("-")[-1] == name.split("-")[-1])
        cases[f"another page ({other})"] = Image.open(SPEC / "snapshots" / f"{other}.png").convert("RGB"), False
        cases["negative"] = ImageOps.invert(original), False
        for label, (image, should_pass) in cases.items():
            content, colour = likeness(png(original), png(image))
            passes = content >= FOUND and colour >= FLAT
            wrong += passes != should_pass
            print(f"{'ok   ' if passes == should_pass else 'WRONG'} {name:24} {label:34} content {content:.2f} colour {colour:.2f}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
