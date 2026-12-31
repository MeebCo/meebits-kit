# Meebits Kit: guide for coding agents

This file tells coding agents (Claude Code, Codex, Cursor, Antigravity, Devin, and custom scripts) how to load, animate, render, and export Meebits accurately using this repository.

## 1. Non-Negotiable Animation Rule

**Never hand-keyframe or procedurally invent full-body Meebit motion from scratch.**
Agents that improvise bone rotations on this rig introduce mirrored-arm bugs, forward knee hyperextension, and foot-twist wiggle on local X.

Always drive full-body motion from the **122 official motion clips** in `blender/meebits_kit/motions/*.json`:
- **Blender:** use `meebits_kit.motion.apply(rig, name)` (auto-selects `male`, `female`, or `visitor`).
- **Game / Web engines (Three.js, Godot, Unity, Unreal):** either read the JSON format directly (converting axes as documented in Section 4) or batch-bake animation-only GLBs with `scripts/bake_motions_glb.py`.
- **Facial speech and blinks (Human Meebits in Blender 5.2+):** use `meebits_kit.mouth.add(rig)` and `meebits_kit.mouth.lip_sync(rig, cues)` with Rhubarb Lip Sync JSON.
- Only layer small, justified additive tweaks (head look-at, subtle prop hand contact) on top of an official motion clip.

## 2. Repository Map

| Path | Purpose |
|---|---|
| `blender/meebits_kit/core.py` | `load(token, pose_name, location)`, `fetch(token)`, `pose(rig, name)`, `meshes_of(rig)`, `lowest_point(rig)`, `height(rig)` |
| `blender/meebits_kit/motion.py` | `names()`, `load(name)`, `body_type(rig)`, `apply(rig, name, move=True, body=None, start=1, preserve_fps=False)`, `stop(rig)` |
| `blender/meebits_kit/look.py` | `apply(scene=None, resolution=(1080, 1350))`: the house look (AgX, warm sun, floor, eye level camera) |
| `blender/meebits_kit/mouth.py` | `add(rig)`, `read_cues(path)`, `lip_sync(rig, data, start=1)`. Human Meebits only, Blender 5.2 or newer |
| `blender/meebits_kit/wallpaper.py` | `make(token, scene_name, out_dir)`, `build(token, scene_name)`: iPhone spatial Lock Screen wallpapers |
| `blender/meebits_kit/motions/` | 122 official motion JSON files (23 Bailey core at 30 fps + 99 Cascadeur across 9 categories at 24 fps) |
| `scripts/bake_motions_glb.py` | Headless Blender batch baker to animation-only `.glb` clips + automated rig QA |
| `scripts/qa_motions.py` | Offline (no-Blender) validator for motion JSON schema, axes, contact, and loop seams |
| `scripts/fetch_sprites.py` | On-demand fetcher & cache for official `640×640` (`8×8` × `80×80` px) 2D sprite sheets (`docs/sprite-sheets.md`) |
| `scripts/import_cascadeur_fbx.py` | Converts baked 24 fps Cascadeur FBX clips into the 3-skeleton native JSON format |
| `unreal/meebits_kit_unreal.py` | Unreal Engine Editor Python importer |
| `unreal/meebit_to_unreal.py` | Headless Blender converter: decompresses meshopt/WebP CDN GLB into plain GLB + PNG textures |
| `tools/render.py` | Headless Blender CLI renderer with House Look |
| `tools/wallpaper.py` | Headless Blender CLI spatial wallpaper generator |
| `.claude/skills/meebit-wallpaper/SKILL.md` | Claude Code skill for spatial wallpaper generation |

## 3. Skeleton & Coordinate Conventions

- **Rig:** Unreal Engine 5 mannequin bone naming (`87` bones for male/non-human Meebits, `95` bones for female Meebits).
- **Skeleton variants:** Determined automatically from rest-pose shoulder-to-wrist length (`upperarm_l` to `hand_l`):
  - `female`: `0.336 m` (female Human Meebits)
  - `male`: `0.370 m` (male Humans, Pigs, Elephants, Robots, Skeletons, Dissected)
  - `visitor`: `0.652 m` (Visitors)
- **Blender space:** Z-up, character faces `-Y`, character left side (`_l`) is `+X`, units in metres.
- **glTF / Three.js space:** Y-up, character faces `+Z`, character left side (`_l`) is `+X`, units in metres.
- **CDN GLB extensions:** Files from `https://cdn.meebco.com/meebco-site/glb/<00000>.glb` use `EXT_meshopt_compression`, `EXT_texture_webp`, and `KHR_mesh_quantization`. Tools that require uncompressed geometry or PNG textures (Unreal, Khronos glTF-Sample-Assets, VRM exporters) must decompress through Blender (see `unreal/meebit_to_unreal.py`) or `glTF-Transform`.
- **2D Sprite Sheets:** All 20,000 official `640×640` transparent PNG sprite sheets (`8×8` grid of `80×80` px walk/run & standing cells) are served on demand at `https://files.meebits.app/sprites/<00000>.png` and mirrored in bulk on Google Drive (`https://drive.google.com/drive/folders/10IZfqYBACdmfha7cNtGccTwURUjTRtN6`). See `docs/sprite-sheets.md` and `scripts/fetch_sprites.py`.

## 4. Playing the 122 Motions Outside Blender (Three.js / Web / Godot / Unity)

Every JSON file in `blender/meebits_kit/motions/*.json` has this structure:

```json
{
  "name": "walk1",
  "fps": 30,
  "category": "walk",
  "loop": true,
  "travel": true,
  "by": "Bailey, MeebCo",
  "types": {
    "male": {
      "speed": 0.807,
      "frames": [
        { "pelvis": [w, x, y, z], "spine_01": [w, x, y, z], "pelvis_offset": [x, y, z] }
      ]
    },
    "female": { "...": "..." },
    "visitor": { "...": "..." }
  }
}
```

Key implementation rules for non-Blender runtimes:
1. **25 animated bones per frame:** `pelvis`, `spine_01`..`spine_05`, `neck_01`, `neck_02`, `head`, `clavicle_l`, `upperarm_l`, `lowerarm_l`, `hand_l`, `clavicle_r`, `upperarm_r`, `lowerarm_r`, `hand_r`, `thigh_l`, `calf_l`, `foot_l`, `ball_l`, `thigh_r`, `calf_r`, `foot_r`, `ball_r`. Unlisted bones (fingers, twist bones) inherit their parent's pose.
2. **Axis conversion (Blender -> glTF / Three.js):**
   - Vector `[x, y, z]` -> `[x, z, -y]`
   - Quaternion `[w, x, y, z]` -> Three.js order `[x, z, -y, w]`
3. **Retargeting formula:** Each frame quaternion is the bone's delta rotation from T-pose in the character's root space (not local bone space). Compute posed world orientation `Q_posed = Q_motion * Q_rest`, then local bone quaternion `Q_local = inv(Q_parent_posed) * Q_posed`. Enforce hemisphere continuity (`dot(q_prev, q_curr) < 0` -> negate `q_curr`) to avoid slerp flips.
4. **Frame rate:** Bailey's 23 core motions run at `30` fps; the 99 Cascadeur motions run at `24` fps. Always read `clip["fps"]` instead of hardcoding a frame rate.

## 5. Verification Commands

Run these after any code or motion change. Both need Python 3.10 or newer; the Python that ships with macOS is too old.

```bash
python3 scripts/qa_motions.py blender/meebits_kit/motions --strict
python3 -m pip install pytest && python3 -m pytest tests
```

The strict motion check exits 1 on a clean checkout, because of three known clips: `chat1` and `chat2` (loop seam) and
`locomotion_stairs_up_var_a` (female version, feet float). Any other failure is yours.

When running headless Blender renders or bakes:
- Always pass `-b --factory-startup --python-exit-code 1` (plus `--online-mode` only when fetching a missing model from the CDN).
- Never `SIGKILL` a running GPU render mid-frame.
- Never commit `.glb`, `.blend` (other than `MeebMouth.blend`), rendered images/videos, or credentials.

## 6. Rights & Brand Rules for Agents

- **Code & motions licence:** MIT (`LICENSE`).
- **Character artwork rights:** Separate from MIT. Do not bundle, redistribute or ship a Meebit model unless the user owns that Meebit or has a licence from its holder. MeebCo's Builder Licence, with a named cast of company characters, is not published yet. If the user can't say which case applies, ask before you ship.
- **Public copy:** Describe Meebits as rigged 3D characters. In code, `token` is just the character number.
- **No generative images for public assets:** Render real 3D scenes with modeled geometry, materials, and lighting instead of generating images with diffusion models.
- **Never alter logos:** Use official unmodified MeebCo / Meebits marks only.
