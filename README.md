# imgshrink

Batch image resize/optimize.

## Overview

The one tool in this catalog with a real dependency (Pillow) -- there's no
standard-library image codec worth reinventing one for. Resizes anything
over a max dimension (default 1920px on the longest side) and re-saves
with optimization/quality settings, reporting the before/after size for
each file and a total.

## Install

```
pip install pillow
```

## Usage

```
python3 imgshrink.py <directory> [--out OUT_DIR] [--max-dimension N] [--quality N] [--recursive]
```

Without `--out`, files are overwritten in place. `--max-dimension 0`
disables resizing and only re-encodes with the given quality.

## Example

```
$ python3 imgshrink.py ~/Pictures/export --max-dimension 1600 --quality 75 --recursive
photo1.jpg: 4526580 -> 612340 bytes (86% smaller)
photo2.png: 2109300 -> 890120 bytes (58% smaller)
total: 6635880 -> 1502460 bytes (77% smaller)
```

## Notes

- RGBA/palette images are converted to RGB automatically when the output
  is JPEG (JPEG has no alpha channel and would otherwise fail to save).
- A file that fails to process is skipped with a message to stderr rather
  than aborting the whole batch.

## License

MIT, see `LICENSE`.
