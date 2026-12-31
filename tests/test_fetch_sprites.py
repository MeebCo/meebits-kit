"""Offline tests for scripts/fetch_sprites.py."""
from __future__ import annotations

import io
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import fetch_sprites


def make_fake_png(width: int = 640, height: int = 640) -> bytes:
    ihdr_body = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    ihdr = struct.pack(">I", len(ihdr_body)) + b"IHDR" + ihdr_body + b"\x00\x00\x00\x00"
    return fetch_sprites.PNG_SIGNATURE + ihdr


class FetchSpritesTests(unittest.TestCase):
    def test_sprite_url_and_validation(self) -> None:
        self.assertEqual(fetch_sprites.sprite_url(1), "https://files.meebits.app/sprites/00001.png")
        self.assertEqual(fetch_sprites.sprite_url(8506), "https://files.meebits.app/sprites/08506.png")
        self.assertEqual(fetch_sprites.sprite_url(20000), "https://files.meebits.app/sprites/20000.png")
        for bad in (0, -5, 20001, True, "8506"):
            with self.assertRaises(ValueError):
                fetch_sprites.sprite_url(bad)  # type: ignore[arg-type]

    def test_grid_metadata_and_cell_rect(self) -> None:
        self.assertEqual(len(fetch_sprites.ROWS), 8)
        self.assertEqual(fetch_sprites.ROWS[7]["facing"], "front")
        self.assertEqual(fetch_sprites.ROWS[7]["action"], "stand")
        self.assertEqual(fetch_sprites.cell_rect(0, 0), (0, 0, 80, 80))
        self.assertEqual(fetch_sprites.cell_rect(7, 0), (0, 560, 80, 80))
        self.assertEqual(fetch_sprites.cell_rect(7, 7), (560, 560, 80, 80))
        with self.assertRaises(ValueError):
            fetch_sprites.cell_rect(8, 0)
        with self.assertRaises(ValueError):
            fetch_sprites.cell_rect(0, -1)

    def test_validate_png_dimensions(self) -> None:
        self.assertEqual(fetch_sprites.validate_sprite_png(make_fake_png(640, 640)), (640, 640))
        with self.assertRaises(ValueError):
            fetch_sprites.validate_sprite_png(make_fake_png(320, 320))
        with self.assertRaises(ValueError):
            fetch_sprites.validate_sprite_png(b"not a png")

    def test_fetch_caches_and_reuses_local_file(self) -> None:
        calls = []
        payload = make_fake_png(640, 640)

        def fake_opener(req, timeout=30.0):
            calls.append((req.full_url, timeout))
            return io.BytesIO(payload)

        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cache"
            first = fetch_sprites.fetch_sprite(8506, cache_dir=cache, opener=fake_opener)
            second = fetch_sprites.fetch_sprite(8506, cache_dir=cache, opener=fake_opener)
            self.assertEqual(first, second)
            self.assertEqual(first.name, "08506.png")
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][0], "https://files.meebits.app/sprites/08506.png")

            # Force re-downloads
            fetch_sprites.fetch_sprite(8506, cache_dir=cache, force=True, opener=fake_opener)
            self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
