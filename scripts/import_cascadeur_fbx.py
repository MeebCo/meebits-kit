"""Convert a directory or file of baked Cascadeur FBXs to native Meebit motions.

blender -b --factory-startup --disable-autoexec --python scripts/import_cascadeur_fbx.py -- --input PATH
"""
import argparse
import json
import math
import re
import sys
from itertools import pairwise
from pathlib import Path
from statistics import median

import bpy

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from motion_geometry import (
    BODY_TYPES,
    BONES,
    CATEGORIES,
    OFFICIAL,
    REST_LEG,
    category_key,
    dot,
    feet,
    locomotion_cycle,
    lowest_foot,
    seated_context,
)

BLENDER_DIR = SCRIPT_DIR.parent / "blender"
MOTIONS_DIR = BLENDER_DIR / "meebits_kit" / "motions"
FPS = 24
FBX_MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"
STANDING_IDLES, SITTING_IDLES = map(category_key, CATEGORIES[:2])
FEMALE_XY_SCALE = .959  # female / male X and Y pelvis offsets on the official idles
MIN_AUTHORED_TRAVEL = .10
REPEAT_POSITION_M = .002
REPEAT_QUAT_DOT = math.cos(math.radians(1) / 2)


def clean_name(stem):
    unversioned = re.sub(r"[_\- ]v[_\- ]?\d+$", "", stem, flags=re.IGNORECASE)
    return category_key(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", unversioned)).removeprefix("anim_")


def manifest_clips(path):
    if path is None:
        return {}
    manifest = json.loads(path.read_text())
    if manifest["fps"] != FPS:
        raise ValueError(f"{path}: expected a {FPS} fps manifest")
    clips = {}
    for category, records in manifest["categories"].items():
        for record in records:
            name = record["name"]
            if name in clips:
                raise ValueError(f"{path}: duplicate manifest filename {name}")
            clips[name] = (category, record)
    return clips


def inputs(args):
    if args.input.is_file():
        files = [args.input]
    elif args.input.is_dir():
        files = sorted(p for p in args.input.rglob("*") if p.is_file() and p.suffix.lower() == ".fbx")
    else:
        files = []
    if not files:
        raise ValueError(f"No FBX inputs found at {args.input}")
    if args.name is not None and not args.input.is_file():
        raise ValueError("--name requires a single FBX file, not a directory")
    manifest = manifest_clips(args.manifest)
    seen = set()
    for path in files:
        with path.open("rb") as source:
            if path.suffix.lower() != ".fbx" or source.read(len(FBX_MAGIC)) != FBX_MAGIC:
                raise ValueError(f"{path}: not a binary FBX")
        found = manifest.get(path.name)
        if args.manifest is not None and found is None:
            raise ValueError(f"{path}: not present in {args.manifest}")
        if found and "size" in found[1] and path.stat().st_size != found[1]["size"]:
            raise ValueError(f"{path}: byte size differs from {args.manifest}")
        name = args.name if args.name is not None else clean_name(path.stem)
        if not re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)*", name):
            raise ValueError(f"{path}: invalid snake_case motion name {name!r}")
        if name in OFFICIAL:
            raise ValueError(f"{path}: refusing to overwrite official motion {name!r}")
        if name in seen:
            raise ValueError(f"{path}: duplicate output motion name {name!r}")
        target = args.output_dir / f"{name}.json"
        if target.resolve().stem in OFFICIAL:
            raise ValueError(f"{path}: refusing to overwrite official motion at {target.resolve()}")
        seen.add(name)
        category = args.category or (found[0] if found else path.resolve().parent.name)
        cycle = locomotion_cycle(clean_name(path.stem), category)
        loop = args.loop if args.loop is not None else category_key(category) in (STANDING_IDLES, SITTING_IDLES) or cycle
        yield path, target, category, loop, args.travel or (cycle and loop)


def sample_fbx(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "FINISHED" not in bpy.ops.import_scene.fbx(filepath=str(path)):
        raise ValueError(f"{path}: Blender could not import the FBX")
    scene = bpy.context.scene
    rig = scene.objects.get("root")
    if not rig or rig.type != "ARMATURE" or not rig.animation_data or not rig.animation_data.action:
        raise ValueError(f"{path}: missing animated root armature")
    for obj in list(scene.objects):
        if obj.type == "MESH":
            bpy.data.objects.remove(obj, do_unlink=True)
    action = rig.animation_data.action
    first, last = map(round, action.frame_range)
    if last < first or any(abs(raw - rounded) > 1e-4 for raw, rounded in zip(action.frame_range, (first, last))):
        raise ValueError(f"{path}: animation does not have an integer frame range")
    fps = scene.render.fps / scene.render.fps_base
    if not math.isclose(fps, FPS, abs_tol=1e-5):
        raise ValueError(f"{path}: expected {FPS} fps, got {fps:g}")
    source = {name: name for name in BONES}
    if "head_old" in rig.data.bones:
        source["head"] = "head_old"
    missing = set(source.values()) - set(rig.data.bones.keys())
    if missing:
        raise ValueError(f"{path}: missing bones: {', '.join(sorted(missing))}")
    scene.frame_set(first)
    rest_world = rig.matrix_world.copy()
    rest = {name: (rest_world @ rig.data.bones[raw].matrix_local).to_quaternion().inverted()
            for name, raw in source.items()}
    pelvis_rest = rest_world @ rig.data.bones["pelvis"].head_local
    frames = []
    for frame in range(first, last + 1):
        scene.frame_set(frame)
        world = rig.matrix_world
        row = {}
        for name, raw in source.items():
            q = (world @ rig.pose.bones[raw].matrix).to_quaternion() @ rest[name]
            if q.w < 0:
                q.negate()
            row[name] = tuple(q)
        row["pelvis_offset"] = tuple(world @ rig.pose.bones["pelvis"].head - pelvis_rest)
        frames.append(row)
    return rig, frames


def closing_sample(frames, travel):
    """Return a closing sample only when the source contains complete repeated periods."""
    first = frames[0]

    def matches(a, b, drift=0.):
        x, y, z = a["pelvis_offset"]
        return (
            math.dist((x, y + drift, z), b["pelvis_offset"]) <= REPEAT_POSITION_M
            and all(abs(dot(a[bone], b[bone])) >= REPEAT_QUAT_DOT for bone in BONES)
        )

    if matches(first, frames[-1]):
        return None
    count = len(frames)
    for period in range(2, count // 2 + 1):
        if count % period:
            continue
        laps = count // period
        y_per_lap = frames[period]["pelvis_offset"][1] - first["pelvis_offset"][1]
        if not travel or -y_per_lap * laps < MIN_AUTHORED_TRAVEL:
            y_per_lap = 0.
        if all(matches(frames[i % period], frames[i], (i // period) * y_per_lap)
               for i in range(period, count)):
            x, y, z = first["pelvis_offset"]
            return {**first, "pelvis_offset": (x, y + laps * y_per_lap, z)}
    return None


def bake_in_place(frames, travel):
    """Extract net authored forward root motion; leave already in-place cycles alone."""
    if not travel or len(frames) < 2:
        return 0.0
    forward = frames[0]["pelvis_offset"][1] - frames[-1]["pelvis_offset"][1]
    if forward < MIN_AUTHORED_TRAVEL:
        return 0.0
    for i, row in enumerate(frames):
        x, y, z = row["pelvis_offset"]
        row["pelvis_offset"] = (x, y + forward * i / (len(frames) - 1), z)
    return forward * FPS / (len(frames) - 1)


def stride_speed(points):
    """Estimate in-place pace from the rearward speed of low sole points."""
    candidates = []
    for before, after in pairwise(points):
        for side in "lr":
            for a, b in zip(before[side], after[side]):
                pace = (b[1] - a[1]) * FPS
                if min(a[2], b[2]) <= .06 and abs(a[2] - b[2]) <= .025 and pace > .05:
                    candidates.append(pace)
    return median(candidates) if candidates else 0.0


def retarget(frames, travel, seated, authored_speed, *, appended_closure=False):
    # Deltas already use world-oriented rest axes, so motion.apply() will resolve
    # them against each character's own rest orientations and proportions.
    source_points = [feet(row, REST_LEG["male"]) for row in frames]
    out = {}
    for body in BODY_TYPES:
        rows = []
        points = []
        for row, source_feet in zip(frames, source_points):
            x, y, z = row["pelvis_offset"]
            if body == "female":
                x, y = x * FEMALE_XY_SCALE, y * FEMALE_XY_SCALE
                if not seated:
                    source_low = lowest_foot(source_feet)
                    target_low = lowest_foot(feet({**row, "pelvis_offset": (x, y, z)}, REST_LEG[body]))
                    # Match near-ground stance without snapping feet to the ground or hiding bad bakes.
                    contact = max(0., min(1., 1 - max(0., source_low - .04) / .10))
                    z += contact * (source_low - target_low)
            offset = (x, y, z)
            points.append(feet({**row, "pelvis_offset": offset}, REST_LEG[body]))
            rows.append({**{bone: [round(v, 4) for v in row[bone]] for bone in BONES},
                         "pelvis_offset": [round(v, 5) for v in offset]})
        pace = (authored_speed or stride_speed(points[:-1] if appended_closure else points)) if travel else 0.
        if authored_speed and body == "female":
            pace *= FEMALE_XY_SCALE
        out[body] = {"speed": round(pace, 3), "frames": rows}
    return out


def export_glb(rig, target, output):
    sys.path.insert(0, str(BLENDER_DIR))
    from meebits_kit import motion

    motion.DIR = str(target.parent)
    motion._cache.pop(target.stem, None)
    if "head" not in rig.data.bones:
        rig.data.bones["head_old"].name = "head"
    rig.animation_data_clear()
    motion.apply(rig, target.stem, move=False, body="male")
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    output.mkdir(parents=True, exist_ok=True)
    result = bpy.ops.export_scene.gltf(
        filepath=str(output / f"{target.stem}.glb"), export_format="GLB",
        use_selection=True, export_animation_mode="ACTIVE_ACTIONS", export_force_sampling=True,
        export_bake_animation=True,
    )
    if "FINISHED" not in result:
        raise ValueError(f"Failed to export {target.stem}.glb")


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=MOTIONS_DIR)
    parser.add_argument("--glb-dir", type=Path)
    parser.add_argument("--category")
    parser.add_argument("--name")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--loop", action=argparse.BooleanOptionalAction)
    parser.add_argument("--travel", action="store_true")
    parser.add_argument("--by", default="Bailey, MeebCo")
    args = parser.parse_args(argv)
    try:
        # Validate every input/output name before writing anything in batch mode.
        for path, target, category, loop, travel in list(inputs(args)):
            rig, frames = sample_fbx(path)
            closure = closing_sample(frames, travel) if loop else None
            if closure is not None:
                frames.append(closure)
            speed = bake_in_place(frames, travel)
            variants = retarget(frames, travel, seated_context(target.stem, category), speed,
                                appended_closure=closure is not None)
            clip = {"name": target.stem, "fps": FPS, "category": category, "loop": loop,
                    "travel": travel, "by": args.by, "types": variants}
            serialized = json.dumps(clip, separators=(",", ":"), allow_nan=False)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(serialized)
            print(f"Wrote {target}: {len(frames)} frames @ {FPS} fps")
            if args.glb_dir:
                export_glb(rig, target, args.glb_dir)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
