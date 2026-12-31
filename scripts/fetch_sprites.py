#!/usr/bin/env python3
"""Fetch and cache official 2D Meebits sprite sheets (640x640, 8x8 grid of 80x80 cells).

Sprite sheets are hosted on demand at https://files.meebits.app/sprites/<00000>.png
and mirrored in bulk on Google Drive:
https://drive.google.com/drive/folders/10IZfqYBACdmfha7cNtGccTwURUjTRtN6

No character artwork files live inside this repository. See README.md#rights for
character artwork terms.
"""
from __future__ import annotations

import argparse
import os
import platform
import shutil
import struct
import sys
import urllib.error
import urllib.request
from pathlib import Path

SPRITE_CDN = "https://files.meebits.app/sprites/{:05d}.png"
DRIVE_FOLDER_URL = "https://drive.google.com/drive/folders/10IZfqYBACdmfha7cNtGccTwURUjTRtN6"
USER_AGENT = "meebits-kit/0.3.0"

SHEET_SIZE = 640
GRID_COLS = 8
GRID_ROWS = 8
CELL_SIZE = 80
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# 8x8 grid layout (each cell is 80x80 px, transparent RGBA PNG).
ROWS: tuple[dict[str, object], ...] = (
    {"row": 0, "facing": "right", "action": "walk_run", "frames": 8},
    {"row": 1, "facing": "back", "action": "walk_run", "frames": 8},
    {"row": 2, "facing": "left", "action": "walk_run", "frames": 8},
    {"row": 3, "facing": "front", "action": "walk_run", "frames": 8},
    {"row": 4, "facing": "right", "action": "stand", "frames": 8},
    {"row": 5, "facing": "back", "action": "stand", "frames": 8},
    {"row": 6, "facing": "left", "action": "stand", "frames": 8},
    {"row": 7, "facing": "front", "action": "stand", "frames": 8},
)


def validate_token(token: int) -> int:
    if isinstance(token, bool) or not isinstance(token, int) or not (1 <= token <= 20000):
        raise ValueError(f"Meebit token must be an integer between 1 and 20000, got {token!r}")
    return token


def sprite_url(token: int) -> str:
    return SPRITE_CDN.format(validate_token(token))


def default_cache_dir() -> Path:
    override = os.environ.get("MEEBITS_KIT_CACHE")
    if override:
        return Path(override).expanduser() / "sprites"
    system = platform.system()
    if system == "Darwin":
        base = Path.home() / "Library" / "Caches" / "meebits-kit"
    elif system == "Windows":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "meebits-kit"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "meebits-kit"
    return base / "sprites"


def validate_sprite_png(data: bytes) -> tuple[int, int]:
    """Verify PNG signature and IHDR dimensions match the official 640x640 sheet."""
    if len(data) < 24 or data[:8] != PNG_SIGNATURE or data[12:16] != b"IHDR":
        raise ValueError("Invalid PNG data (missing PNG signature or IHDR header)")
    width, height = struct.unpack(">II", data[16:24])
    if (width, height) != (SHEET_SIZE, SHEET_SIZE):
        raise ValueError(f"Expected {SHEET_SIZE}x{SHEET_SIZE} sprite sheet, got {width}x{height}")
    return width, height


def cell_rect(row: int, col: int) -> tuple[int, int, int, int]:
    """Return (x, y, width, height) pixel rectangle for a cell in the 8x8 sheet."""
    if not (0 <= row < GRID_ROWS) or not (0 <= col < GRID_COLS):
        raise ValueError(f"Cell ({row}, {col}) out of bounds for {GRID_ROWS}x{GRID_COLS} grid")
    return (col * CELL_SIZE, row * CELL_SIZE, CELL_SIZE, CELL_SIZE)


def fetch_sprite(
    token: int,
    cache_dir: Path | str | None = None,
    *,
    force: bool = False,
    timeout: float = 30.0,
    opener=None,
) -> Path:
    """Download a Meebit's 640x640 sprite sheet once and return its local cached path."""
    token = validate_token(token)
    target_dir = Path(cache_dir) if cache_dir is not None else default_cache_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / f"{token:05d}.png"
    if dest.is_file() and not force:
        validate_sprite_png(dest.read_bytes())
        return dest

    req = urllib.request.Request(sprite_url(token), headers={"User-Agent": USER_AGENT})
    fetch_fn = opener if opener is not None else urllib.request.urlopen
    with fetch_fn(req, timeout=timeout) as resp:
        data = resp.read()
    validate_sprite_png(data)
    tmp = dest.with_suffix(".png.tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fetch official 640x640 (8x8 grid) Meebits sprite sheets on demand."
    )
    parser.add_argument("tokens", type=int, nargs="+", help="Meebit token IDs (1..20000)")
    parser.add_argument("--cache-dir", type=Path, default=None, help="Cache directory override")
    parser.add_argument("--output-dir", type=Path, default=None, help="Optional folder to copy sheets into")
    parser.add_argument("--force", action="store_true", help="Re-download even if cached")
    args = parser.parse_args(argv)

    if args.output_dir is not None:
        args.output_dir.mkdir(parents=True, exist_ok=True)

    for token in args.tokens:
        try:
            cached = fetch_sprite(token, cache_dir=args.cache_dir, force=args.force)
        except (ValueError, urllib.error.URLError, OSError) as exc:
            print(f"error: #{token}: {exc}", file=sys.stderr)
            return 1
        out = cached
        if args.output_dir is not None:
            out = args.output_dir / cached.name
            if out.resolve() != cached.resolve():
                shutil.copy2(cached, out)
        print(f"#{token:05d} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
