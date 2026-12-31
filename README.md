# Meebits Kit

**122 official MIT-licensed motions and rigged 3D characters for agentic worlds, AI agents, games, and films.** Use them in Blender, Unreal Engine,
Three.js, Godot, or Unity.

![Male, female and Visitor Meebits in six of the motions](docs/images/motions.png)

> Looking for a live, voice-first **3D body for AI agents** with an MCP server? Pair this kit with **[Walter (`MeebCo/walter-public`)](https://github.com/MeebCo/walter-public)**.
> Replacing the retired 2021 `meebits-blender-utils` repo? You are in the right place.

Type a number and you get that Meebit at the right scale, with its own materials, on a real skeleton. Then pick a
motion. There are 23 core clips (idles, walks, runs, chats, greetings, presenting) and 99 more made in Cascadeur:
sitting, standing up, stairs, conversation, classroom, coding, props and reactions. Each one is a plain JSON file with
a version for every Meebit skeleton, and the kit picks the right one for you.

There's no account and no API key. The kit downloads a character once, and after that it's a GLB on your disk. The
motions are files in this repo.

In Blender, one more click sets up the house look MeebCo uses for its films: AgX, a warm low sun, a plain floor and a
camera at the Meebits' eye level. Every image in this README was rendered by the kit itself.

> **Before you ship something:** the code, the motions and MeebMouth are MIT. The characters are not.
> See [Rights](#rights) for what is settled today and what is still coming.

| Where | What |
|---|---|
| [`blender/meebits_kit`](blender/meebits_kit) | The Blender add-on (Blender 4.2 or newer, tested on 5.2) |
| [`blender/meebits_kit/motions`](blender/meebits_kit/motions) | All 122 official motions as plain JSON any engine can read |
| [MeebMouth](blender/meebits_kit/MeebMouth.md) | Speech, blinks and lip sync for Human Meebits only, in Blender 5.2 or newer |
| [`unreal`](unreal) | The Unreal Engine importer (tested on 5.9) |
| [`scripts/bake_motions_glb.py`](scripts/bake_motions_glb.py) | Batch-bakes motions to game-ready animation-only GLB clips with automated rig QA |
| [`scripts/qa_motions.py`](scripts/qa_motions.py) | Audits motion JSON files offline (schema, axes, ground contact, loop seams) without Blender |
| [`scripts/fetch_sprites.py`](scripts/fetch_sprites.py) | Fetches and caches official `640×640` 2D Meebits sprite sheets on demand |
| [`docs/sprite-sheets.md`](docs/sprite-sheets.md) | 2D sprite sheet grid spec (`8×8` × `80×80` px), on-demand CDN URL, and bulk Google Drive archive |
| [`tools/render.py`](tools/render.py) | Renders Meebits with the house look from the command line |
| [`tools/wallpaper.py`](tools/wallpaper.py) | Makes an iPhone spatial Lock Screen wallpaper of any Meebit |
| [`.claude/skills/meebit-wallpaper`](.claude/skills/meebit-wallpaper) | A Claude Code skill that renders and checks the spatial wallpaper for you |
| [`AGENTS.md`](AGENTS.md) | Read this first if you are a coding agent |
| [`docs/agentic-worlds.md`](docs/agentic-worlds.md) | Architecture guide for building agentic worlds across Blender, Unreal, Three.js, Godot, Unity, and Walter MCP |
| [`docs/vs-alternatives.md`](docs/vs-alternatives.md) | Comparison against Ready Player Me (retired), VRM packs, text-to-mesh prototypes, and MetaHuman |
| [`docs/faq.md`](docs/faq.md) | Licensing, engine support, lip sync, and common questions |
| [`llms.txt`](llms.txt) / [`llms-full.txt`](llms-full.txt) | Concise and full machine-readable references for AI search and coding agents |

## Blender

### Install

1. [Download the Blender extension (`meebits_kit-0.3.0.zip`)](https://github.com/MeebCo/meebits-kit/releases/download/v0.3.0/meebits_kit-0.3.0.zip)
   with all 122 motions included, or build it from the repository root with Blender 5.2 or newer:

   ```bash
   mkdir -p dist
   blender --command extension build --source-dir blender/meebits_kit --output-dir dist
   ```

2. In Blender, go to **Edit > Preferences > Get Extensions**, open the menu in the top right corner, choose **Install from Disk**, and pick `meebits_kit-0.3.0.zip`.
3. Turn on **Allow Online Access** under **Preferences > System**. The kit downloads each Meebit GLB from the MeebCo CDN the first time you load it and keeps a local copy, so every later load works offline.

### Use

Open the sidebar in the 3D view (`N`) and find the **Meebits** tab.

- **Token**: the Meebit's number, 1 to 20000.
- **Pose**: arms down (the standard pose) or the T-pose the model ships in.
- **Load Meebit** places the Meebit at the 3D cursor, feet on the cursor, facing `-Y`. Load as many as you like; each one gets its own collection.
- **Pose Meebits** switches the pose of the selected Meebits.
- **Motion** and **Play Motion** apply any of the 122 official motions to the selected Meebits; press Play in the timeline to watch. With **Walk forward** enabled, walks and runs carry the Meebit forward at the pace of its feet. **Stop** clears the motion.
- **House Look** adds lights, sky, floor, and camera, sets AgX and Cycles, and frames every Meebit in the scene in a 4:5 portrait. Run it again after moving characters and it reframes.
- **Render** renders the camera view.

The rig is a normal Blender armature, so you can pose it by hand or layer additive adjustments on top of any motion clip.

![Meebit 8506 with the house look](docs/images/08506.png)

### MeebMouth

**Human Meebits only, in Blender 5.2 or newer.** Check [Rights](#rights) before you start.

Bailey built MeebMouth for MeebCo. The Geometry Nodes modifier opens a mouth in the head, moves the teeth and tongue, and animates the eyelids while leaving the original model mesh intact.

1. Load your Human Meebit and leave its rig selected in Object Mode.
2. Open **Meebits > MeebMouth | Humans only** in the sidebar and click **Add MeebMouth**.
3. Press Play for automatic speech and blinks. For recorded dialogue, place the playhead at the start of the line and choose **Import Rhubarb JSON**. Add the audio separately.

The [MeebMouth guide and example](blender/meebits_kit/MeebMouth.md) covers manual sliders, sound-to-shape mapping, and dialogue timing. The Unreal importer loads the original model without this Blender modifier.

### From the command line

```bash
blender -b --factory-startup --online-mode --python tools/render.py -- 8506 -o renders/08506.png
```

Pass several character numbers and they stand in a row, left to right as the camera sees them. `--motion greet1 --frame 60` renders a moment from any of the 122 motions. `--size 1920x1080`, `--samples 256`, `--pose T_POSE`, and `--blend scene.blend` do what they say.

### From your own scripts

```python
import sys
sys.path.insert(0, "/path/to/meebits-kit/blender")
from meebits_kit import core, look, motion

rig = core.load(8506)          # download once, import, arms down; returns the armature
motion.apply(rig, "walk1")     # any of the 122 official motions as an action on the rig
look.apply()                   # the house look, framing every Meebit in the scene
```

## 122 official motions

![Five Meebits rendered by the kit with the house look](docs/images/lineup.png)

Every clip in [`blender/meebits_kit/motions`](blender/meebits_kit/motions) comes in three skeleton versions: `male` (also shared by Pig, Elephant, Robot, Skeleton, and Dissected Meebits), `female`, and `visitor`. The kit measures the character's shoulder-to-wrist arm length and picks the matching skeleton automatically.

| Pack | Clips | Frame rate | Examples |
|---|---:|---:|---|
| Bailey core | 23 | 30 fps | `idle1` to `idle5`, `walk1` to `walk5`, `run1` to `run3`, `chat1` to `chat3`, `greet1` to `greet4`, `present1` to `present3` |
| 01 Standing idles | 13 | 24 fps | `idle_arms_crossed_idle_var_a`, `idle_hands_in_pockets_idle_var_a`, `idle_phone_call_standing_var_a` |
| 02 Sitting idles | 18 | 24 fps | `idle_chair_neutral_idle_var_a` to `_f`, `idle_leaning_forward_elbows_on_desk_var_a` to `_e` |
| 03 Transitions | 8 | 24 fps | `transition_sit_to_stand_chair_var_a`, `transition_turn_in_place_180_var_a`, `transition_walk_start_stop_var_a` |
| 04 Locomotion | 15 | 24 fps | `locomotion_walk_casual_var_a` to `_d`, `locomotion_jog_var_a`, `locomotion_stairs_up_var_a` |
| 05 Gestures & reactions | 14 | 24 fps | `gesture_wave_hello_var_a`, `gesture_shrug_var_a`, `gesture_clap_var_a`, `gesture_thumbs_up_var_a` |
| 06 Conversation | 4 | 24 fps | `conversation_talking_casual_gestures_var_a`, `conversation_listening_occasional_nods_var_a` |
| 07 Classroom | 12 | 24 fps | `classroom_raise_hand_seated_var_a`, `classroom_teacher_lecturing_gestures_var_a`, `classroom_writing_notes_seated_var_a` |
| 08 Computer & coding | 10 | 24 fps | `computer_typing_on_laptop_focused_var_a`, `computer_pair_programming_pointing_at_screen_var_a`, `computer_celebration_code_works_fist_pump_var_a` |
| 09 Props | 5 | 24 fps | `props_backpack_on_off_var_a`, `props_drinking_seated_var_a`, `props_headphones_on_off_var_a` |
| **Total** | **122** | 24 / 30 fps | Full catalog and schema in [`blender/meebits_kit/motions/README.md`](blender/meebits_kit/motions/README.md) |

60 clips loop and 62 play once. Each file says which in its `loop` field. Props such as chairs, desks, phones and stairs are not included.

Walks and runs are baked in place with their ground speed stored beside the keyframes (`speed`, in metres per second). The files are plain JSON, documented in [`blender/meebits_kit/motions/README.md`](blender/meebits_kit/motions/README.md), so you can play them in Three.js, Godot, Unity, Unreal, or your own engine.

### Batch-bake to game-ready GLB clips

Bake motions for `male`, `female`, and `visitor` skeletons into lightweight animation-only `.glb` clips (ready for Three.js, Godot, Unity, or Unreal) with a `manifest.json` and automated rig QA checks:

```bash
blender -b --factory-startup --online-mode --python-exit-code 1 --python scripts/bake_motions_glb.py -- \
  --output-dir /tmp/meebits_motions_glb \
  --contact-sheet /tmp/meebits_rig_qa.png
```

Check the motion files without Blender (Python 3.10 or newer):

```bash
python3 scripts/qa_motions.py blender/meebits_kit/motions --strict
```

Today 119 of the 122 pass. Three have small known flaws: `chat1` and `chat2` show a visible jump where the loop restarts,
and the feet float for a few frames in the female version of `locomotion_stairs_up_var_a`.

Run the tests, also on Python 3.10 or newer:

```bash
python3 -m pip install pytest
python3 -m pytest tests
```

## Unreal Engine

```text
py "/path/to/meebits-kit/unreal/meebits_kit_unreal.py" 8506
```

Run that in the Output Log with the command box set to `Cmd`. Once it finishes you have:

- `/Game/Meebits/Meebit_08506/Meebit_08506`: one skeletal mesh with a material slot per part
- its skeleton and physics asset
- `ArmsDown`: an animation that holds the standard pose
- the official motion clips as animations in the version for this Meebit's skeleton (pass `motions=[...]` to pick a subset, or `motions="none"`)
- clean PNG textures and materials (`head_BaseColor`, `head_ORM`, `head_Normal`, and so on)

The Meebit is placed in the open level in the `ArmsDown` pose, scaled to centimetres and facing `+Y`. From Python inside Unreal:

```python
import meebits_kit_unreal as mk          # add the unreal folder to Project Settings > Python > Additional Paths
mk.import_meebit(8506, location=(0, 0, 0), yaw=-90)
mk.import_meebit(1, place=False)         # import only
mk.import_meebit(3, motions=["idle1", "walk1"])   # selected clips only; motions="none" for none
```

Turn on the **Python Editor Script Plugin** in Unreal and keep Blender installed. You never have to open Blender by hand: Unreal's glTF importer cannot read meshopt geometry and WebP textures directly, so the kit invokes Blender in the background to write a plain GLB with PNG textures first. Set `MEEBITS_BLENDER` if Blender lives in a custom path.

## iPhone spatial wallpapers

![Meebits 8506 and 2785 in the space capsule and the gift box, with a Lock Screen clock drawn on top](docs/images/wallpapers.png)

*Wallpapers made by the kit, with the Lock Screen clock and buttons drawn on top to show where they land.*

iOS 26 turns a Lock Screen photo into a spatial scene when the subject separates cleanly from the background. The kit frames the head against the clock digits, renders at 2x resolution (`2640 x 5736`) so the cut-out stays sharp, and outputs a JSON quality report.

```bash
blender -b --factory-startup --online-mode --python tools/wallpaper.py -- 8506 --preview
blender -b --factory-startup --online-mode --python tools/wallpaper.py -- 8506
```

Two scenes ship in the kit: `--scene capsule` (default; uses NASA Visible Earth maps downloaded once, about 75 MB) and `--scene giftbox`. Open Claude Code in this repo and ask for a spatial wallpaper to run the [`meebit-wallpaper`](.claude/skills/meebit-wallpaper/SKILL.md) skill automatically.

## The models

- The kit fetches standard GLB files from `https://cdn.meebco.com/meebco-site/glb/<id>.glb`, zero-padded to five digits (`08506.glb`), about 375 KB each.
- Official 2D sprite sheets (`640×640` transparent PNGs, `8×8` grid of `80×80` px walk/run & standing cells) are available on demand at `https://files.meebits.app/sprites/<id>.png`, in bulk on [Google Drive](https://drive.google.com/drive/folders/10IZfqYBACdmfha7cNtGccTwURUjTRtN6), or via `python3 scripts/fetch_sprites.py <id>`. See [`docs/sprite-sheets.md`](docs/sprite-sheets.md).
- Each Meebit has up to eight skinned parts (body, head, jaw, hat, upper, lower, legs, shoes), each with base colour, ORM, and normal maps, on one rig: 87 bones (UE5 mannequin bone naming), or 95 bones for female Meebits.
- Models ship in a T-pose, in metres, facing `-Y` in Blender (and `+Z` in glTF/Three.js), with the character's left side at `+X`.
- Downloads cache locally in Blender's extension folder when used as an add-on, or `~/Library/Caches/meebits-kit` on macOS, `%LOCALAPPDATA%\meebits-kit` on Windows, and `~/.cache/meebits-kit` on Linux. Override with `MEEBITS_KIT_CACHE`.
- No character model or sprite files live inside this repository.

## Using with coding agents and building agentic worlds

Read [`AGENTS.md`](AGENTS.md) if you are connecting Claude Code, Codex, Cursor, or another coding agent to this repository. It documents the Python API, the 122-motion JSON schema, glTF coordinate conversion, and QA commands so agents do not improvise broken bone rotations from scratch.

- **[Building Agentic Worlds](docs/agentic-worlds.md):** Full stack guide connecting LLMs, Walter MCP, Three.js/Godot/Unity GLB baking, and headless Blender/Unreal renders.
- **[Comparisons](docs/vs-alternatives.md):** How Meebits Kit and Walter compare with Ready Player Me (retired), VRM avatar packs, text-to-mesh tools, and MetaHuman.
- **[FAQ](docs/faq.md):** Licensing, rights, lip sync, and migration from `meebits-blender-utils`.
- **AI index:** [`llms.txt`](llms.txt) and [`llms-full.txt`](llms-full.txt).

## Rights

**Code, motions, and MeebMouth (MIT):** The kit's code, all 122 official motions, and the MeebMouth node group are under the [MIT License](LICENSE). Use them in commercial work, modify them, and ship them.

**Meebits character artwork (Public & Builder License v1.0 / Holder License):** MIT does not cover Meebit 3D models or artwork. You can use Meebits characters under two separate paths:

- **Holders:** If you hold a Meebit (or hold a written license from its holder), you keep full personal and commercial rights to that Meebit with no revenue cap under the [Meebits Holder License](https://meebits.com/legal/license).
- **Public & Builders (up to US$100,000 gross revenue per entity):** Anyone may integrate Meebits into games, apps, AI agents, agentic worlds, videos, streams, open-source tools, templates, and research under the [Meebits Public & Builder License v1.0](LICENSE-ART.md) (`https://meebits.com/legal/public-license`), provided you:
  1. **Do not infringe MeebCo corporate marks** (for example, do not call a project "The Meebits Game" or use MeebCo/Meebits logos; descriptive credit like "Built with Meebits Kit" is permitted).
  2. **Do not monetize individual Meebits you do not hold** (no single-character merch, paid skins/DLC, raw 3D asset packs, tokens/NFTs, or adopting an unowned Meebit as a company mascot or paid spokesperson). For zero-objection default characters, use MeebCo's Company-Held Safe Harbor cast (`#5061`, `#8614`, `#8473`, `#14155`); verified holder objections on other IDs carry a clean 14-day swap window.
  3. **Stay at or below US$100,000 gross revenue per entity** (rolling 12 months, including affiliates). Above US$100,000, get written permission (a commercial license) from MeebCo at `legal@meebco.com` within 60 days.

See [LICENSE-ART.md](LICENSE-ART.md) and [NOTICE](NOTICE) for full terms. The Meebits and MeebCo names and logos are trademarks of The Meebit Company (MeebCo) and are not covered by MIT.

The Earth in the wallpaper capsule uses NASA's Blue Marble, Black Marble and GEBCO relief maps (NASA Visible Earth and
Earth Observatory). The kit downloads them from NASA. Credit NASA if you share an image that shows the Earth.
