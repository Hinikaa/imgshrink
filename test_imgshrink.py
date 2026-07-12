"""Run with: python3 test_imgshrink.py -- generates and processes real images with Pillow."""

import os
import tempfile

from PIL import Image

from imgshrink import find_images, shrink


def test_find_images_filters_extensions_and_recursion():
    with tempfile.TemporaryDirectory() as tmp:
        Image.new("RGB", (10, 10)).save(os.path.join(tmp, "a.png"))
        open(os.path.join(tmp, "b.txt"), "w").close()
        sub = os.path.join(tmp, "sub")
        os.mkdir(sub)
        Image.new("RGB", (10, 10)).save(os.path.join(sub, "c.jpg"))

        flat = list(find_images(tmp, recursive=False))
        assert len(flat) == 1 and flat[0].endswith("a.png")

        recursive = sorted(find_images(tmp, recursive=True))
        assert len(recursive) == 2


def test_shrink_resizes_when_over_max_dimension():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "big.png")
        Image.new("RGB", (4000, 2000), color=(200, 100, 50)).save(path)

        original, new = shrink(path, path, max_dimension=1000, quality=80)
        assert original == (4000, 2000)
        assert new == (1000, 500)
        with Image.open(path) as img:
            assert img.size == (1000, 500)


def test_shrink_leaves_small_images_unresized():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "small.png")
        Image.new("RGB", (100, 100)).save(path)
        original, new = shrink(path, path, max_dimension=1920, quality=80)
        assert original == new == (100, 100)


def test_shrink_converts_rgba_to_rgb_for_jpeg_output():
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "alpha.png")
        Image.new("RGBA", (200, 200), color=(10, 20, 30, 128)).save(src)
        out = os.path.join(tmp, "out.jpg")
        # would raise if RGBA weren't converted to RGB first -- JPEG has no alpha channel
        shrink(src, out, max_dimension=0, quality=80)
        with Image.open(out) as img:
            assert img.mode == "RGB"


def test_shrink_actually_reduces_file_size_for_a_real_photo_like_image():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "photo.jpg")
        # noisy gradient, closer to a real photo than a flat color (which would compress to nothing either way)
        img = Image.new("RGB", (3000, 2000))
        pixels = img.load()
        for x in range(0, 3000, 4):
            for y in range(0, 2000, 4):
                pixels[x, y] = (x % 256, y % 256, (x + y) % 256)
        img.save(path, quality=95)
        before = os.path.getsize(path)

        shrink(path, path, max_dimension=800, quality=70)
        after = os.path.getsize(path)
        assert after < before, f"expected a smaller file, got {before} -> {after}"


if __name__ == "__main__":
    test_find_images_filters_extensions_and_recursion()
    test_shrink_resizes_when_over_max_dimension()
    test_shrink_leaves_small_images_unresized()
    test_shrink_converts_rgba_to_rgb_for_jpeg_output()
    test_shrink_actually_reduces_file_size_for_a_real_photo_like_image()
    print("ok")
