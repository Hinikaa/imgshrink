<div align="center">
  <img src="logo.png" alt="imgshrink logo" width="110" />
  <h1>imgshrink</h1>
  <p>A fast batch image resizer, format converter, and EXIF stripper powered by Pillow.</p>

  <p>
    <a href="https://github.com/Hinikaa/imgshrink/actions/workflows/ci.yml">
      <img src="https://github.com/Hinikaa/imgshrink/actions/workflows/ci.yml/badge.svg" alt="CI" />
    </a>
    <a href="LICENSE">
      <img src="https://img.shields.io/github/license/Hinikaa/imgshrink" alt="License" />
    </a>
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/Pillow-image%20codec-ff9e64" alt="Pillow" />
  </p>
</div>

![imgshrink demo](demo.gif)

## What is imgshrink?

`imgshrink` is a single-file Python CLI for shrinking image directories down to web-ready sizes. It downscales anything larger than a target max dimension (default `1920px` on the longest side), converts between WebP, JPEG, and PNG (or keeps each file's original format), optionally strips EXIF and ICC metadata after baking in EXIF orientation, and prints a per-file and total savings table.

It exists because resizing a folder of camera exports or blog assets shouldn't require remembering `mogrify` flags or writing a throwaway Pillow script every time. Everything lives in [`imgshrink.py`](imgshrink.py) with Pillow as its only runtime dependency.

## Install

Requires Python 3.10+ and [Pillow](https://python-pillow.org/).

### Install as a CLI command

```sh
git clone https://github.com/Hinikaa/imgshrink.git
cd imgshrink
pip install .
```

That installs the `imgshrink` executable via [`pyproject.toml`](pyproject.toml).

### Run directly from the repo

```sh
pip install -r requirements.txt
python3 imgshrink.py --help
```

## Quick tour

### Preview savings with `--dry-run`

Before touching any files, `--dry-run` encodes in memory and prints the projected dimensions, byte sizes, and total savings:

```text
$ python3 imgshrink.py assets --out dist -r --format webp --strip-exif --dry-run --no-color
imgshrink v0.2.0  ·  4 files  ·  format: webp  ·  max: 1920px  ·  q=82  ·  strip-exif  ·  dry-run

File                     Dimensions                 Before      After    Saved
──────────────────────────────────────────────────────────────────────────────
hero.png -> .webp        2400x1350 -> 1920x1080   860.2 KB    19.3 KB   -97.8%
portrait.jpg -> .webp    2800x2100 -> 1920x1440   373.7 KB    25.9 KB   -93.1%
blog/cover.jpg -> .webp  3200x1800 -> 1920x1080   373.4 KB    20.4 KB   -94.5%
blog/shot.png -> .webp   1600x900 (kept)          464.6 KB    14.2 KB   -96.9%
──────────────────────────────────────────────────────────────────────────────
Total (4 ok)                                        2.0 MB    79.8 KB   -96.1%
Dry run: no files were modified.
```

### Convert & resize in parallel

Drop `--dry-run` and pass `-j` / `--workers` to write output files across a thread pool while preserving subdirectory layout under `--out`:

```text
$ python3 imgshrink.py assets --out dist -r --format webp --strip-exif -j 4 --no-color
imgshrink v0.2.0  ·  4 files  ·  format: webp  ·  max: 1920px  ·  q=82  ·  strip-exif

File                     Dimensions                 Before      After    Saved
──────────────────────────────────────────────────────────────────────────────
hero.png -> .webp        2400x1350 -> 1920x1080   860.2 KB    19.3 KB   -97.8%
portrait.jpg -> .webp    2800x2100 -> 1920x1440   373.7 KB    25.9 KB   -93.1%
blog/cover.jpg -> .webp  3200x1800 -> 1920x1080   373.4 KB    20.4 KB   -94.5%
blog/shot.png -> .webp   1600x900 (kept)          464.6 KB    14.2 KB   -96.9%
──────────────────────────────────────────────────────────────────────────────
Total (4 ok)                                        2.0 MB    79.8 KB   -96.1%
```

### Machine-readable output with `--json`

Pass `--json` to emit per-file results and aggregate totals for build scripts or CI checks:

```json
$ python3 imgshrink.py /tmp/tmp210rai54/assets/blog --out /tmp/tmp210rai54/json_out --format webp --max-dimension 1280 --dry-run --json
{
  "version": "0.2.0",
  "directory": "/tmp/tmp210rai54/assets/blog",
  "out": "/tmp/tmp210rai54/json_out",
  "dry_run": true,
  "format": "webp",
  "max_dimension": 1280,
  "quality": 82,
  "strip_exif": false,
  "workers": 8,
  "files": [
    {
      "source": "/tmp/tmp210rai54/assets/blog/cover.jpg",
      "output": "/tmp/tmp210rai54/json_out/cover.webp",
      "status": "dry-run",
      "original_dimensions": [
        3200,
        1800
      ],
      "new_dimensions": [
        1280,
        720
      ],
      "before_bytes": 382389,
      "after_bytes": 10660,
      "saved_bytes": 371729,
      "saved_percent": 97.21,
      "error": null
    },
    {
      "source": "/tmp/tmp210rai54/assets/blog/shot.png",
      "output": "/tmp/tmp210rai54/json_out/shot.webp",
      "status": "dry-run",
      "original_dimensions": [
        1600,
        900
      ],
      "new_dimensions": [
        1280,
        720
      ],
      "before_bytes": 475754,
      "after_bytes": 10058,
      "saved_bytes": 465696,
      "saved_percent": 97.89,
      "error": null
    }
  ],
  "summary": {
    "total_files": 2,
    "processed": 2,
    "failed": 0,
    "total_before_bytes": 858143,
    "total_after_bytes": 20718,
    "total_saved_bytes": 837425,
    "total_saved_percent": 97.59
  }
}
```

## Options & reference

```text
usage: imgshrink [-h] [--out OUT] [--max-dimension MAX_DIMENSION]
                 [--quality QUALITY] [-r] [--format {webp,jpeg,png,auto}]
                 [--strip-exif] [--dry-run] [-j WORKERS] [--json] [--no-color]
                 [-V]
                 directory
```

| Flag | Default | What it does |
|---|---|---|
| `directory` | *(required)* | Directory containing source images |
| `--out OUT` | in-place | Output directory (mirrors relative subdirectories; omits to overwrite/write alongside source) |
| `--max-dimension N` | `1920` | Longest side in pixels; `0` disables resizing and only re-encodes/converts |
| `--quality N` | `82` | JPEG/WebP quality (`1`–`100` accepted, recommended `1`–`95`) |
| `-r`, `--recursive` | off | Recursively scan subdirectories |
| `--format {webp,jpeg,png,auto}` | `auto` | Target output format (`auto` preserves each file's extension/format) |
| `--strip-exif` | off | Strip EXIF and ICC color profile metadata after applying EXIF orientation |
| `--dry-run` | off | Encode in memory and report projected sizes without writing files |
| `-j N`, `--workers N` | `min(8, cpu_count)` | Number of parallel worker threads |
| `--json` | off | Emit machine-readable JSON summary to stdout |
| `--no-color` | off | Disable ANSI colors (also honors a non-empty `NO_COLOR` env var and non-TTY stdout) |
| `-V`, `--version` | — | Print `imgshrink <version>` and exit |
| `-h`, `--help` | — | Show help message and exit |

Supported input extensions: `.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`, `.tiff`.

### Python API

`imgshrink` can also be imported directly:

- `find_images(directory, recursive=False)` — yields matching image paths in deterministic sorted order.
- `process_image(path, out_path, max_dimension=1920, quality=82, *, target_format="auto", strip_exif=False, dry_run=False)` — returns an `ImageResult` dataclass (`source`, `output`, `status`, `original_size`, `new_size`, `before_bytes`, `after_bytes`, `saved_bytes`, `saved_percent`, `error`).
- `shrink(...)` — backward-compatible wrapper returning `(original_size, new_size)`.

## What imgshrink doesn't do

- **No upscaling:** Images whose longest side is already `<= --max-dimension` keep their original dimensions (they are still re-encoded or converted).
- **No animated image support:** `imgshrink` targets still images (`.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`, `.tiff`) rather than animated GIF/APNG sequences.
- **No size-regression skip:** Converting an already-tiny indexed PNG to lossy WebP or JPEG can occasionally produce a larger file. Run `--dry-run` first if you want to inspect projected sizes.
- **No automatic backups:** Omitting `--out` overwrites files in place (or writes converted sibling files when `--format` changes the extension). Use `--out` or `--dry-run` when testing new settings.

## How it compares

| Feature | `imgshrink` | `mogrify` (ImageMagick) | `cwebp` / `jpegoptim` | One-off Pillow script |
|---|---|---|---|---|
| Zero native CLI install beyond Python + Pillow | **yes** | no | no | yes |
| Aspect-preserving `--max-dimension` resize | **yes** | yes | separate step | manual |
| Batch WebP / JPEG / PNG conversion | **yes** | yes | single codec | manual |
| EXIF orientation baked in before `--strip-exif` | **yes** | `-auto-orient -strip` | varies | easy to miss |
| `--dry-run` & before/after savings table | **yes** | no | partial | manual |
| Structured `--json` summary | **yes** | no | no | manual |

## Under the hood

- **Orientation-safe EXIF stripping:** Every image passes through `ImageOps.exif_transpose()` on load so rotated phone photos stay upright even when `--strip-exif` removes all EXIF and ICC profile bytes.
- **Format-aware mode conversion:** `_convert_mode_for_format()` converts `RGBA`/`P` images to `RGB` before saving JPEG, and normalizes unsupported modes for PNG and BMP instead of crashing mid-batch.
- **Atomic file writes:** Encoded bytes are buffered in memory (`io.BytesIO`) and written via `tempfile.mkstemp` + `os.replace()` in the destination directory, so an interrupted run never leaves a truncated image behind.
- **Parallel batching with deterministic output:** `ThreadPoolExecutor` processes images concurrently (Pillow releases the GIL during C-level resize/encode work) while `pool.map()` preserves sorted file order in both the summary table and JSON output.
- **Resilient error handling:** Corrupt or unreadable files print `skip <path>: <reason>` to stderr, appear as `ERROR` in the summary table (`"status": "error"` in JSON), and never abort the rest of the batch.
- **Automated tests:** [`test_imgshrink.py`](test_imgshrink.py) covers file discovery, resizing, RGBA-to-JPEG conversion, WebP/JPEG batching with nested directories, EXIF orientation + stripping, `--dry-run`, `-j` parallel workers, `--json`, `--no-color` / `NO_COLOR`, corrupt file handling, and CLI flags across Python 3.10–3.13 in [CI](.github/workflows/ci.yml).

## License

MIT License — see [`LICENSE`](LICENSE).
