#!/usr/bin/env python3
"""Batch image resize/optimize. The one tool in this catalog with a real
dependency (Pillow) -- there's no stdlib image codec worth reinventing
one for."""

import argparse
import os
import sys

from PIL import Image

EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"}


def find_images(directory, recursive):
    if recursive:
        for root, _dirs, files in os.walk(directory):
            for name in files:
                if os.path.splitext(name)[1].lower() in EXTS:
                    yield os.path.join(root, name)
    else:
        for name in os.listdir(directory):
            if os.path.splitext(name)[1].lower() in EXTS:
                yield os.path.join(directory, name)


def shrink(path, out_path, max_dimension, quality):
    with Image.open(path) as img:
        img = img.convert("RGB") if img.mode in ("P", "RGBA") and out_path.lower().endswith((".jpg", ".jpeg")) else img
        original_size = img.size

        if max_dimension and max(img.size) > max_dimension:
            ratio = max_dimension / max(img.size)
            new_size = (round(img.width * ratio), round(img.height * ratio))
            img = img.resize(new_size, Image.LANCZOS)

        save_kwargs = {}
        ext = os.path.splitext(out_path)[1].lower()
        if ext in (".jpg", ".jpeg", ".webp"):
            save_kwargs["quality"] = quality
            save_kwargs["optimize"] = True
        elif ext == ".png":
            save_kwargs["optimize"] = True

        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        img.save(out_path, **save_kwargs)

    return original_size, img.size


def main(argv=None):
    parser = argparse.ArgumentParser(description="Batch resize/optimize images.")
    parser.add_argument("directory")
    parser.add_argument("--out", default=None, help="output directory; defaults to overwriting in place")
    parser.add_argument("--max-dimension", type=int, default=1920, help="longest side, in pixels; 0 disables resizing")
    parser.add_argument("--quality", type=int, default=82, help="JPEG/WEBP quality, 1-95")
    parser.add_argument("--recursive", action="store_true")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.directory):
        print(f"error: '{args.directory}' is not a directory", file=sys.stderr)
        return 1

    images = list(find_images(args.directory, args.recursive))
    if not images:
        print("no image files found")
        return 0

    total_before = 0
    total_after = 0
    for path in images:
        if args.out:
            rel = os.path.relpath(path, args.directory)
            out_path = os.path.join(args.out, rel)
        else:
            out_path = path

        before_bytes = os.path.getsize(path)
        try:
            shrink(path, out_path, args.max_dimension, args.quality)
        except Exception as e:
            print(f"skip {path}: {e}", file=sys.stderr)
            continue
        after_bytes = os.path.getsize(out_path)
        total_before += before_bytes
        total_after += after_bytes
        pct = 100 * (1 - after_bytes / before_bytes) if before_bytes else 0
        print(f"{path}: {before_bytes} -> {after_bytes} bytes ({pct:.0f}% smaller)")

    if total_before:
        pct = 100 * (1 - total_after / total_before)
        print(f"total: {total_before} -> {total_after} bytes ({pct:.0f}% smaller)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
