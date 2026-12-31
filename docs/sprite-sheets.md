# Official 2D Meebits Sprite Sheets

Every one of the 20,000 Meebits has an official transparent 2D pixel-art sprite sheet (`640 × 640` PNG, `8 × 8` grid of `80 × 80` px cells, ~15–25 KB each).

No character sprite files live inside this repository (matching the 3D GLB policy). Fetch individual sheets on demand over HTTPS, or grab the full 20,000-sheet archive from Google Drive.

## Where to Get Them

- **On-demand CDN (no account or API key):**
  `https://files.meebits.app/sprites/<id>.png`
  Zero-padded to five digits (`https://files.meebits.app/sprites/08506.png`) or bare (`8506.png`).
- **Bulk archive (all 20,000 sheets on Google Drive):**
  [Google Drive — Meebits Sprite Sheets](https://drive.google.com/drive/folders/10IZfqYBACdmfha7cNtGccTwURUjTRtN6)

## Fetch With the Kit

Use [`scripts/fetch_sprites.py`](../scripts/fetch_sprites.py) (standard-library Python 3.10+, zero extra packages) to download and cache sheets locally:

```bash
python3 scripts/fetch_sprites.py 8506 2263 17600 --output-dir ./sprites
```

Or from Python:

```python
from scripts.fetch_sprites import fetch_sprite, cell_rect, ROWS

path = fetch_sprite(8506)          # caches under MEEBITS_KIT_CACHE/sprites/08506.png
front_stand_rect = cell_rect(7, 0) # (0, 560, 80, 80)
```

Downloads cache under `MEEBITS_KIT_CACHE/sprites/` (or the default OS cache folder alongside 3D GLBs) and verify the PNG signature and `640 × 640` dimensions automatically.

## Grid Layout (`640 × 640`, `8 × 8` × `80 × 80` px)

Origin `(0, 0)` is top-left. Columns `0`–`7` advance across the 8 frames of each row.

| Row | Y range (px) | Facing | Action | Frames |
|---:|---|---|---|---:|
| `0` | `0..79` | Right | Walk / run cycle | 8 |
| `1` | `80..159` | Back | Walk / run cycle | 8 |
| `2` | `160..239` | Left | Walk / run cycle | 8 |
| `3` | `240..319` | Front | Walk / run cycle | 8 |
| `4` | `320..399` | Right | Standing / idle | 8 |
| `5` | `400..479` | Back | Standing / idle | 8 |
| `6` | `480..559` | Left | Standing / idle | 8 |
| `7` | `560..639` | Front | Standing / idle | 8 |

## Tips for 3D Games & Dense Crowds

- **Hybrid 3D + 2D crowds:** Render close foreground Meebits with full 3D rigged GLBs + `meebits-kit` motions, and pack 64 unique `80 × 80` front-standing cells (`row 7, col 0`) into a single `640 × 640` PNG atlas (~15–20 KB) for hundreds of Y-billboarded background/grandstand spectators in 1 draw call.
- **Crisp edges:** Align each cropped sprite's lowest opaque pixel to row `78` (1 px margin from cell bottom), use `alphaTest: 0.5`, nearest-neighbor magnification (`NearestFilter`), and disable mipmaps (or inset UVs slightly inside each `1/8` cell) so neighboring cells never bleed.

## Rights

The fetcher script and documentation in this repository are MIT-licensed. The Meebit sprite artwork itself is separate from MIT — see [Rights](../README.md#rights) before shipping character artwork.
