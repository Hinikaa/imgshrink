#!/usr/bin/env python3
"""Batch image resize, format conversion, and EXIF stripping powered by Pillow."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import io
import json
import os
import sys
import tempfile
from typing import Iterable

from PIL import Image, ImageOps

__version__ = "0.2.0"

EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"}

FORMAT_TO_EXT = {
    "webp": ".webp",
    "jpeg": ".jpg",
    "png": ".png",
}

FORMAT_TO_PIL = {
    "webp": "WEBP",
    "jpeg": "JPEG",
    "png": "PNG",
}

EXT_TO_PIL = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
    ".bmp": "BMP",
    ".tiff": "TIFF",
    ".tif": "TIFF",
}

EXIF_SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP", "TIFF"}
ICC_SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP", "TIFF"}


@dataclass
class ImageResult:
    """Outcome of processing a single image."""

    source: str
    output: str
    status: str
    original_size: tuple[int, int] | None
    new_size: tuple[int, int] | None
    before_bytes: int
    after_bytes: int
    error: str | None = None

    @property
    def saved_bytes(self) -> int:
        return self.before_bytes - self.after_bytes

    @property
    def saved_percent(self) -> float:
        if self.before_bytes <= 0:
            return 0.0
        return 100.0 * (1.0 - (self.after_bytes / self.before_bytes))

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "output": self.output,
            "status": self.status,
            "original_dimensions": list(self.original_size) if self.original_size else None,
            "new_dimensions": list(self.new_size) if self.new_size else None,
            "before_bytes": self.before_bytes,
            "after_bytes": self.after_bytes,
            "saved_bytes": self.saved_bytes,
            "saved_percent": round(self.saved_percent, 2),
            "error": self.error,
        }


def find_images(directory: str, recursive: bool = False) -> Iterable[str]:
    """Yield image paths inside directory in deterministic sorted order."""
    if recursive:
        for root, dirs, files in os.walk(directory):
            dirs.sort()
            for name in sorted(files):
                if os.path.splitext(name)[1].lower() in EXTS:
                    yield os.path.join(root, name)
    else:
        for name in sorted(os.listdir(directory)):
            full_path = os.path.join(directory, name)
            if os.path.isfile(full_path) and os.path.splitext(name)[1].lower() in EXTS:
                yield full_path


def resolve_output_path(
    source_path: str,
    input_dir: str,
    out_dir: str | None,
    target_format: str = "auto",
) -> str:
    """Compute the destination path for a processed image."""
    if out_dir:
        rel = os.path.relpath(source_path, input_dir)
        base_out = os.path.join(out_dir, rel)
    else:
        base_out = source_path

    if target_format != "auto":
        stem, _ = os.path.splitext(base_out)
        return stem + FORMAT_TO_EXT[target_format]
    return base_out


def _resolve_pil_format(out_path: str, target_format: str, fallback_format: str | None) -> str:
    if target_format != "auto":
        return FORMAT_TO_PIL[target_format]
    ext = os.path.splitext(out_path)[1].lower()
    if ext in EXT_TO_PIL:
        return EXT_TO_PIL[ext]
    if fallback_format:
        return fallback_format
    raise ValueError(f"Unsupported output extension: {ext or '(none)'}")


def _convert_mode_for_format(img: Image.Image, pil_format: str) -> Image.Image:
    if pil_format == "JPEG" and img.mode not in ("L", "RGB", "CMYK"):
        return img.convert("RGB")
    if pil_format == "PNG" and img.mode not in ("1", "L", "LA", "P", "RGB", "RGBA"):
        return img.convert("RGB")
    if pil_format == "BMP" and img.mode in ("LA", "PA", "CMYK"):
        return img.convert("RGBA" if "A" in img.mode else "RGB")
    return img


def _write_atomic(out_path: str, data: bytes) -> None:
    parent = os.path.dirname(out_path) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".imgshrink_", dir=parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp_path, out_path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def process_image(
    path: str,
    out_path: str,
    max_dimension: int = 1920,
    quality: int = 82,
    *,
    target_format: str = "auto",
    strip_exif: bool = False,
    dry_run: bool = False,
) -> ImageResult:
    """Resize, convert, and optionally strip EXIF from a single image."""
    before_bytes = os.path.getsize(path)
    resampling = getattr(Image, "Resampling", Image).LANCZOS

    with Image.open(path) as opened:
        opened.load()
        source_format = opened.format
        img = ImageOps.exif_transpose(opened)
        original_size = img.size

        if max_dimension and max(img.size) > max_dimension:
            ratio = max_dimension / max(img.size)
            new_size = (
                max(1, round(img.width * ratio)),
                max(1, round(img.height * ratio)),
            )
            img = img.resize(new_size, resampling)

        pil_format = _resolve_pil_format(out_path, target_format, source_format)
        img = _convert_mode_for_format(img, pil_format)

        save_kwargs: dict = {"format": pil_format}
        if pil_format in ("JPEG", "WEBP"):
            save_kwargs["quality"] = quality
            save_kwargs["optimize"] = True
        elif pil_format == "PNG":
            save_kwargs["optimize"] = True

        if not strip_exif:
            exif_bytes = img.info.get("exif")
            if exif_bytes and pil_format in EXIF_SUPPORTED_FORMATS:
                save_kwargs["exif"] = exif_bytes
            icc_profile = img.info.get("icc_profile")
            if icc_profile and pil_format in ICC_SUPPORTED_FORMATS:
                save_kwargs["icc_profile"] = icc_profile

        buf = io.BytesIO()
        img.save(buf, **save_kwargs)
        encoded = buf.getvalue()
        final_size = img.size

    if not dry_run:
        _write_atomic(out_path, encoded)

    return ImageResult(
        source=path,
        output=out_path,
        status="dry-run" if dry_run else "ok",
        original_size=original_size,
        new_size=final_size,
        before_bytes=before_bytes,
        after_bytes=len(encoded),
    )


def shrink(
    path: str,
    out_path: str,
    max_dimension: int = 1920,
    quality: int = 82,
    *,
    target_format: str = "auto",
    strip_exif: bool = False,
    dry_run: bool = False,
) -> tuple[tuple[int, int], tuple[int, int]]:
    """Backward-compatible wrapper returning (original_size, new_size)."""
    result = process_image(
        path,
        out_path,
        max_dimension=max_dimension,
        quality=quality,
        target_format=target_format,
        strip_exif=strip_exif,
        dry_run=dry_run,
    )
    assert result.original_size is not None and result.new_size is not None
    return result.original_size, result.new_size


def _format_bytes(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    value = float(num_bytes)
    for unit in ("KB", "MB", "GB"):
        value /= 1024.0
        if value < 1024.0 or unit == "GB":
            return f"{value:.1f} {unit}"
    return f"{num_bytes} B"


def _truncate_middle(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    if width <= 5:
        return text[:width]
    keep = (width - 3) // 2
    right = width - 3 - keep
    return f"{text[:keep]}...{text[-right:]}"


def _style(text: str, code: str, use_color: bool) -> str:
    if not use_color or not code:
        return text
    return f"\x1b[{code}m{text}\x1b[0m"


def _format_dims(orig: tuple[int, int] | None, new: tuple[int, int] | None) -> str:
    if not orig or not new:
        return "-"
    o_str = f"{orig[0]}x{orig[1]}"
    if orig == new:
        return f"{o_str} (kept)"
    return f"{o_str} -> {new[0]}x{new[1]}"


def _format_label(res: ImageResult, input_dir: str, out_dir: str | None) -> str:
    src_rel = os.path.relpath(res.source, input_dir)
    src_stem, src_ext = os.path.splitext(src_rel)
    out_base = os.path.relpath(res.output, out_dir) if out_dir else os.path.relpath(res.output, input_dir)
    out_stem, out_ext = os.path.splitext(out_base)
    if src_ext.lower() != out_ext.lower() and src_stem == out_stem:
        return f"{src_rel} -> {out_ext}"
    if res.source != res.output and not out_dir:
        return f"{src_rel} -> {os.path.basename(res.output)}"
    return src_rel


def _render_table(
    results: list[ImageResult],
    input_dir: str,
    out_dir: str | None,
    args: argparse.Namespace,
    use_color: bool,
) -> str:
    ok_results = [r for r in results if r.status != "error"]
    err_count = len(results) - len(ok_results)
    total_before = sum(r.before_bytes for r in ok_results)
    total_after = sum(r.after_bytes for r in ok_results)
    total_pct = 100.0 * (1.0 - (total_after / total_before)) if total_before else 0.0

    max_label = "off" if args.max_dimension == 0 else f"{args.max_dimension}px"
    file_noun = "file" if len(results) == 1 else "files"
    meta_parts = [
        _style(f"imgshrink v{__version__}", "1;93", use_color),
        f"{len(results)} {file_noun}",
        f"format: {args.format}",
        f"max: {max_label}",
        f"q={args.quality}",
    ]
    if args.strip_exif:
        meta_parts.append("strip-exif")
    if args.dry_run:
        meta_parts.append(_style("dry-run", "1;36", use_color))

    header_banner = "  ·  ".join(meta_parts)

    labels = [_format_label(r, input_dir, out_dir) for r in results]
    dims = [_format_dims(r.original_size, r.new_size) for r in results]

    file_w = max([16, *(min(28, len(lbl)) for lbl in labels)])
    dim_w = max([12, *(len(d) for d in dims)])
    before_w = 9
    after_w = 9
    saved_w = 7
    total_w = file_w + dim_w + before_w + after_w + saved_w + 8

    sep = _style("─" * total_w, "90", use_color)
    col_header = (
        f"{'File':<{file_w}}  "
        f"{'Dimensions':<{dim_w}}  "
        f"{'Before':>{before_w}}  "
        f"{'After':>{after_w}}  "
        f"{'Saved':>{saved_w}}"
    )

    lines = [header_banner, "", _style(col_header, "1;97", use_color), sep]

    for res, lbl, dim in zip(results, labels, dims):
        shown_lbl = _truncate_middle(lbl, file_w)
        before_str = _format_bytes(res.before_bytes).rjust(before_w)
        if res.status == "error":
            err_col = _style("ERROR".rjust(saved_w), "91", use_color)
            row = (
                f"{shown_lbl:<{file_w}}  "
                f"{'-':<{dim_w}}  "
                f"{before_str}  "
                f"{'-':>{after_w}}  "
                f"{err_col}"
            )
            lines.append(row)
            continue

        pct = res.saved_percent
        pct_str = f"{-pct:+.1f}%" if pct != 0 else "0.0%"
        pct_color = "92" if pct > 0 else ("93" if pct < 0 else "90")
        dim_color = "36" if res.original_size != res.new_size else "90"
        dim_col = _style(dim.ljust(dim_w), dim_color, use_color)
        after_str = _format_bytes(res.after_bytes).rjust(after_w)
        pct_col = _style(pct_str.rjust(saved_w), pct_color, use_color)
        row = f"{shown_lbl:<{file_w}}  {dim_col}  {before_str}  {after_str}  {pct_col}"
        lines.append(row)

    lines.append(sep)
    total_lbl = f"Total ({len(ok_results)} ok" + (f", {err_count} err)" if err_count else ")")
    total_pct_str = f"{-total_pct:+.1f}%" if total_pct != 0 else "0.0%"
    total_pct_color = "1;92" if total_pct > 0 else ("1;93" if total_pct < 0 else "90")
    total_lbl_col = _style(total_lbl.ljust(file_w), "1;97", use_color)
    total_before_col = _style(_format_bytes(total_before).rjust(before_w), "1;97", use_color)
    total_after_col = _style(_format_bytes(total_after).rjust(after_w), "1;97", use_color)
    total_pct_col = _style(total_pct_str.rjust(saved_w), total_pct_color, use_color)
    footer = f"{total_lbl_col}  {'':<{dim_w}}  {total_before_col}  {total_after_col}  {total_pct_col}"
    lines.append(footer)
    if args.dry_run:
        lines.append(_style("Dry run: no files were modified.", "36", use_color))
    return "\n".join(lines)


def _build_json_payload(results: list[ImageResult], args: argparse.Namespace) -> dict:
    ok_results = [r for r in results if r.status != "error"]
    err_results = [r for r in results if r.status == "error"]
    total_before = sum(r.before_bytes for r in ok_results)
    total_after = sum(r.after_bytes for r in ok_results)
    total_saved = total_before - total_after
    total_pct = 100.0 * (1.0 - (total_after / total_before)) if total_before else 0.0

    return {
        "version": __version__,
        "directory": args.directory,
        "out": args.out,
        "dry_run": args.dry_run,
        "format": args.format,
        "max_dimension": args.max_dimension,
        "quality": args.quality,
        "strip_exif": args.strip_exif,
        "workers": args.workers,
        "files": [r.to_dict() for r in results],
        "summary": {
            "total_files": len(results),
            "processed": len(ok_results),
            "failed": len(err_results),
            "total_before_bytes": total_before,
            "total_after_bytes": total_after,
            "total_saved_bytes": total_saved,
            "total_saved_percent": round(total_pct, 2),
        },
    }


def _build_parser() -> argparse.ArgumentParser:
    default_workers = min(8, os.cpu_count() or 1)
    parser = argparse.ArgumentParser(
        prog="imgshrink",
        description="Batch resize, convert, and optimize images powered by Pillow.",
    )
    parser.add_argument("directory", help="directory containing source images")
    parser.add_argument(
        "--out",
        default=None,
        help="output directory (defaults to overwriting in place)",
    )
    parser.add_argument(
        "--max-dimension",
        type=int,
        default=1920,
        help="longest side in pixels; 0 disables resizing (default: 1920)",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=82,
        help="JPEG/WebP quality, 1-95 (default: 82)",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="recursively scan subdirectories",
    )
    parser.add_argument(
        "--format",
        choices=("webp", "jpeg", "png", "auto"),
        default="auto",
        help="target output format (default: auto)",
    )
    parser.add_argument(
        "--strip-exif",
        action="store_true",
        help="remove EXIF and color profile metadata after applying orientation",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="simulate processing and report projected sizes without writing files",
    )
    parser.add_argument(
        "-j",
        "--workers",
        type=int,
        default=default_workers,
        help=f"number of parallel worker threads (default: {default_workers})",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="emit machine-readable JSON summary to stdout",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colors (also honors NO_COLOR)",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if not os.path.isdir(args.directory):
        print(f"error: '{args.directory}' is not a directory", file=sys.stderr)
        return 1
    if args.max_dimension < 0:
        print("error: --max-dimension must be >= 0", file=sys.stderr)
        return 1
    if not 1 <= args.quality <= 100:
        print("error: --quality must be between 1 and 100", file=sys.stderr)
        return 1
    if args.workers < 1:
        print("error: --workers must be >= 1", file=sys.stderr)
        return 1

    images = list(find_images(args.directory, args.recursive))
    if not images:
        if args.json:
            print(json.dumps(_build_json_payload([], args), indent=2))
        else:
            print("no image files found")
        return 0

    def _run_one(src_path: str) -> ImageResult:
        out_path = resolve_output_path(src_path, args.directory, args.out, args.format)
        try:
            return process_image(
                src_path,
                out_path,
                max_dimension=args.max_dimension,
                quality=args.quality,
                target_format=args.format,
                strip_exif=args.strip_exif,
                dry_run=args.dry_run,
            )
        except Exception as exc:
            before = os.path.getsize(src_path) if os.path.exists(src_path) else 0
            return ImageResult(
                source=src_path,
                output=out_path,
                status="error",
                original_size=None,
                new_size=None,
                before_bytes=before,
                after_bytes=0,
                error=str(exc),
            )

    if args.workers == 1 or len(images) == 1:
        results = [_run_one(p) for p in images]
    else:
        with ThreadPoolExecutor(max_workers=min(args.workers, len(images))) as pool:
            results = list(pool.map(_run_one, images))

    for res in results:
        if res.status == "error":
            print(f"skip {res.source}: {res.error}", file=sys.stderr)

    if args.json:
        print(json.dumps(_build_json_payload(results, args), indent=2))
    else:
        use_color = (
            not args.no_color
            and not os.environ.get("NO_COLOR")
            and sys.stdout.isatty()
        )
        print(_render_table(results, args.directory, args.out, args, use_color))

    return 0


if __name__ == "__main__":
    sys.exit(main())
