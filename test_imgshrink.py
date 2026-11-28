"""Unit and integration tests for imgshrink.

Run with:
    python3 -m unittest discover -v
or:
    python3 test_imgshrink.py
"""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import tempfile
import unittest

from PIL import Image

import imgshrink
from imgshrink import find_images, main, shrink


def _make_noisy_image(size: tuple[int, int], mode: str = "RGB") -> Image.Image:
    """Create a synthetic noisy-gradient image that compresses realistically."""
    w, h = size
    img = Image.new(mode, (w, h))
    pixels = img.load()
    step = 2 if w * h <= 400_000 else 4
    for x in range(0, w, step):
        for y in range(0, h, step):
            r = (x * 3 + y) % 256
            g = (y * 5 + x) % 256
            b = ((x ^ y) * 7) % 256
            if mode == "RGBA":
                pixels[x, y] = (r, g, b, 200)
            else:
                pixels[x, y] = (r, g, b)
    return img


class TestImgshrinkCore(unittest.TestCase):
    def test_find_images_filters_extensions_and_recursion(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (10, 10)).save(os.path.join(tmp, "a.png"))
            with open(os.path.join(tmp, "b.txt"), "w", encoding="utf-8") as fh:
                fh.write("ignore")
            sub = os.path.join(tmp, "sub")
            os.mkdir(sub)
            Image.new("RGB", (10, 10)).save(os.path.join(sub, "c.jpg"))

            flat = list(find_images(tmp, recursive=False))
            self.assertEqual(len(flat), 1)
            self.assertTrue(flat[0].endswith("a.png"))

            recursive = sorted(find_images(tmp, recursive=True))
            self.assertEqual(len(recursive), 2)

    def test_shrink_resizes_when_over_max_dimension(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "big.png")
            Image.new("RGB", (4000, 2000), color=(200, 100, 50)).save(path)

            original, new = shrink(path, path, max_dimension=1000, quality=80)
            self.assertEqual(original, (4000, 2000))
            self.assertEqual(new, (1000, 500))
            with Image.open(path) as img:
                self.assertEqual(img.size, (1000, 500))

    def test_shrink_leaves_small_images_unresized(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "small.png")
            Image.new("RGB", (100, 100)).save(path)
            original, new = shrink(path, path, max_dimension=1920, quality=80)
            self.assertEqual(original, (100, 100))
            self.assertEqual(new, (100, 100))

    def test_shrink_converts_rgba_to_rgb_for_jpeg_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "alpha.png")
            Image.new("RGBA", (200, 200), color=(10, 20, 30, 128)).save(src)
            out = os.path.join(tmp, "out.jpg")
            shrink(src, out, max_dimension=0, quality=80)
            with Image.open(out) as img:
                self.assertEqual(img.format, "JPEG")
                self.assertEqual(img.mode, "RGB")

    def test_shrink_reduces_file_size_for_photo_like_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "photo.jpg")
            _make_noisy_image((3000, 2000)).save(path, quality=95)
            before = os.path.getsize(path)

            shrink(path, path, max_dimension=800, quality=70)
            after = os.path.getsize(path)
            self.assertLess(after, before, f"expected smaller file, got {before} -> {after}")


class TestImgshrinkCLI(unittest.TestCase):
    def _run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with redirect_stdout(out_buf), redirect_stderr(err_buf):
            code = main(argv)
        return code, out_buf.getvalue(), err_buf.getvalue()

    def test_webp_and_jpeg_conversion_preserves_subdirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = os.path.join(tmp, "src")
            nested = os.path.join(src_dir, "nested")
            os.makedirs(nested)
            _make_noisy_image((600, 400), mode="RGBA").save(os.path.join(src_dir, "hero.png"))
            _make_noisy_image((500, 300), mode="RGB").save(os.path.join(nested, "photo.jpg"), quality=95)

            webp_out = os.path.join(tmp, "webp_out")
            code, out, err = self._run_cli(
                [src_dir, "--out", webp_out, "-r", "--format", "webp", "--max-dimension", "300", "--no-color"]
            )
            self.assertEqual(code, 0, err)
            self.assertIn("Total (2 ok)", out)

            hero_webp = os.path.join(webp_out, "hero.webp")
            photo_webp = os.path.join(webp_out, "nested", "photo.webp")
            self.assertTrue(os.path.isfile(hero_webp))
            self.assertTrue(os.path.isfile(photo_webp))
            with Image.open(hero_webp) as im:
                self.assertEqual(im.format, "WEBP")
                self.assertEqual(im.size, (300, 200))
                self.assertEqual(im.mode, "RGBA")

            jpg_out = os.path.join(tmp, "jpg_out")
            code, _, err = self._run_cli(
                [src_dir, "--out", jpg_out, "--format", "jpeg", "--max-dimension", "0", "--no-color"]
            )
            self.assertEqual(code, 0, err)
            hero_jpg = os.path.join(jpg_out, "hero.jpg")
            self.assertTrue(os.path.isfile(hero_jpg))
            self.assertFalse(os.path.exists(os.path.join(jpg_out, "nested")))
            with Image.open(hero_jpg) as im:
                self.assertEqual(im.format, "JPEG")
                self.assertEqual(im.mode, "RGB")
                self.assertEqual(im.size, (600, 400))

    def test_strip_exif_removes_metadata_and_preserves_orientation(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = os.path.join(tmp, "src")
            os.mkdir(src_dir)
            src_path = os.path.join(src_dir, "exif_photo.jpg")

            exif = Image.Exif()
            exif[271] = "SyntheticCam"  # Make
            exif[274] = 6               # Orientation: Rotate 90 CW
            _make_noisy_image((400, 200)).save(src_path, format="JPEG", quality=92, exif=exif)

            kept_dir = os.path.join(tmp, "kept")
            code, _, err = self._run_cli([src_dir, "--out", kept_dir, "--max-dimension", "0"])
            self.assertEqual(code, 0, err)
            with Image.open(os.path.join(kept_dir, "exif_photo.jpg")) as im_kept:
                self.assertEqual(im_kept.size, (200, 400))
                self.assertEqual(im_kept.getexif().get(271), "SyntheticCam")

            stripped_dir = os.path.join(tmp, "stripped")
            code, _, err = self._run_cli(
                [src_dir, "--out", stripped_dir, "--max-dimension", "0", "--strip-exif"]
            )
            self.assertEqual(code, 0, err)
            with Image.open(os.path.join(stripped_dir, "exif_photo.jpg")) as im_stripped:
                self.assertEqual(im_stripped.size, (200, 400))
                self.assertEqual(len(im_stripped.getexif()), 0)
                self.assertNotIn("exif", im_stripped.info)

    def test_dry_run_makes_no_filesystem_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = os.path.join(tmp, "src")
            os.mkdir(src_dir)
            img_path = os.path.join(src_dir, "sample.png")
            _make_noisy_image((1200, 800)).save(img_path)
            with open(img_path, "rb") as fh:
                before_bytes = fh.read()

            out_dir = os.path.join(tmp, "would_create")
            code, out, err = self._run_cli(
                [
                    src_dir,
                    "--out",
                    out_dir,
                    "--format",
                    "webp",
                    "--max-dimension",
                    "600",
                    "--dry-run",
                    "--json",
                ]
            )
            self.assertEqual(code, 0, err)
            self.assertFalse(os.path.exists(out_dir))
            with open(img_path, "rb") as fh:
                self.assertEqual(fh.read(), before_bytes)

            payload = json.loads(out)
            self.assertTrue(payload["dry_run"])
            self.assertEqual(payload["summary"]["processed"], 1)
            self.assertEqual(payload["files"][0]["status"], "dry-run")
            self.assertEqual(payload["files"][0]["new_dimensions"], [600, 400])
            self.assertGreater(payload["files"][0]["after_bytes"], 0)

    def test_parallel_workers_and_recursive_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = os.path.join(tmp, "batch")
            out_dir = os.path.join(tmp, "out")
            os.makedirs(os.path.join(src_dir, "a", "b"))
            for i in range(6):
                parent = src_dir if i < 2 else os.path.join(src_dir, "a", "b")
                _make_noisy_image((400, 300)).save(os.path.join(parent, f"img_{i}.png"))

            code, out, err = self._run_cli(
                [src_dir, "--out", out_dir, "-r", "-j", "4", "--max-dimension", "200", "--json"]
            )
            self.assertEqual(code, 0, err)
            payload = json.loads(out)
            self.assertEqual(payload["workers"], 4)
            self.assertEqual(payload["summary"]["total_files"], 6)
            self.assertEqual(payload["summary"]["processed"], 6)
            self.assertEqual(payload["summary"]["failed"], 0)
            for item in payload["files"]:
                self.assertTrue(os.path.isfile(item["output"]))
                self.assertEqual(item["new_dimensions"], [200, 150])

    def test_json_output_and_empty_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = self._run_cli([tmp, "--json"])
            self.assertEqual(code, 0, err)
            payload = json.loads(out)
            self.assertEqual(payload["version"], imgshrink.__version__)
            self.assertEqual(payload["files"], [])
            self.assertEqual(payload["summary"]["total_files"], 0)

    def test_no_color_and_env_no_color(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_noisy_image((300, 200)).save(os.path.join(tmp, "a.png"))
            prev = os.environ.get("NO_COLOR")
            os.environ["NO_COLOR"] = "1"
            try:
                code, out, err = self._run_cli([tmp, "--dry-run"])
            finally:
                if prev is None:
                    os.environ.pop("NO_COLOR", None)
                else:
                    os.environ["NO_COLOR"] = prev
            self.assertEqual(code, 0, err)
            self.assertNotIn("\x1b[", out)
            self.assertIn("Dry run: no files were modified.", out)

    def test_invalid_directory_and_corrupt_file_handling(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "does_not_exist")
            code, _, err = self._run_cli([missing])
            self.assertEqual(code, 1)
            self.assertIn("is not a directory", err)

            good = os.path.join(tmp, "good.png")
            bad = os.path.join(tmp, "corrupt.jpg")
            _make_noisy_image((300, 200)).save(good)
            with open(bad, "wb") as fh:
                fh.write(b"not a real jpeg")

            code, out, err = self._run_cli([tmp, "--dry-run", "--json"])
            self.assertEqual(code, 0)
            self.assertIn("skip ", err)
            payload = json.loads(out)
            self.assertEqual(payload["summary"]["processed"], 1)
            self.assertEqual(payload["summary"]["failed"], 1)

    def test_help_and_version_flags(self):
        for flag in ("--help", "--version"):
            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                with self.assertRaises(SystemExit) as ctx:
                    main([flag])
            self.assertEqual(ctx.exception.code, 0)
            if flag == "--version":
                self.assertIn(imgshrink.__version__, out_buf.getvalue())
            else:
                self.assertIn("--strip-exif", out_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
