"""Batch-bake Bailey's 23 official Meebit motions into lightweight game-ready GLB clips.

Usage (headless Blender 5.2.2):
    blender -b --factory-startup --online-mode --python-exit-code 1 --python scripts/bake_motions_glb.py -- \\
        --output-dir /tmp/bailey_motions_glb

Optional contact sheet render (Cycles OPTIX GPU, front + side profile of key clips):
    blender -b --factory-startup --online-mode --python-exit-code 1 --python scripts/bake_motions_glb.py -- \\
        --output-dir /tmp/bailey_motions_glb \\
        --contact-sheet /tmp/bailey_rig_qa.png

Each motion is baked for every requested skeleton variant (male, female, visitor) onto an
official Meebit armature and exported as an animation-only binary glTF 2.0 (.glb) clip
ready for Spawn 7, Three.js, Godot, and Unreal Engine, alongside a manifest.json and
automated rig QA verification.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import traceback
from dataclasses import dataclass
from typing import Any

# Skeleton variants supported by Bailey's motion library and their default official Meebit
# reference token IDs (arm lengths: male 0.37 m, female 0.336 m, visitor 0.652 m).
VARIANTS = ("male", "female", "visitor")
DEFAULT_VARIANT_TOKENS = {
    "male": 17600,
    "female": 41,
    "visitor": 776,
}
CONTACT_SHEET_CLIPS = ("idle1", "walk1", "run1", "greet1")

LEG_TWIST_BONES = ("thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r")
CALF_BONES = ("calf_l", "calf_r")
FOOT_CONTACT_BONES = ("foot_l", "foot_r", "ball_l", "ball_r")


@dataclass
class RigQAThresholds:
    """Numerical thresholds for the UE Mannequin Meebit rig QA checks."""

    # Local X is vertical twist on thigh/calf/foot (never apply stride pitch on X).
    max_calf_twist_x_deg: float = 20.0
    max_locomotion_thigh_twist_x_deg: float = 35.0
    max_locomotion_foot_twist_x_deg: float = 30.0
    max_any_leg_twist_x_deg: float = 55.0
    max_leg_twist_x_step_deg: float = 30.0

    # Local Y on calf_l/calf_r is the knee hinge: negative Y bends backward, positive is forward.
    max_calf_forward_y_deg: float = 3.0

    # Both arms must drop out of T-pose (no mirror-arm-up bug).
    # Measured as world-space (lowerarm.head.z - upperarm.head.z) in metres.
    max_arm_min_drop_z: float = -0.10
    max_arm_median_drop_z: float = -0.03
    # Both upperarm_l and upperarm_r use negative local Z (~ -1.18 to -1.28 rad) to lower arms.
    max_upperarm_min_z_rad: float = -0.50

    # Ground contact: lowest foot/ball joint world Z stays near z=0.
    min_foot_ground_z: float = -0.05
    max_foot_ground_z: float = 0.05
    max_foot_frame_z: float = 0.15


def quat_twist_x_deg(w: float, x: float) -> float:
    """Return signed swing-twist angle in degrees around bone local X for quaternion (w, x, y, z)."""
    angle = math.degrees(2.0 * math.atan2(x, w))
    while angle > 180.0:
        angle -= 360.0
    while angle < -180.0:
        angle += 360.0
    return angle


def evaluate_rig_qa_metrics(
    motion_name: str,
    category: str,
    leg_twist_x_series: dict[str, list[float]],
    calf_y_series: dict[str, list[float]],
    arm_drop_z_series: dict[str, list[float]],
    upperarm_local_z_series: dict[str, list[float]],
    min_foot_z_per_frame: list[float],
    thresholds: RigQAThresholds | None = None,
) -> dict[str, Any]:
    """Evaluate all four rig QA checks on sampled per-frame rig metrics.

    Returns a dictionary with `passed` (bool), `failures` (list[str]), and `metrics`.
    """
    th = thresholds or RigQAThresholds()
    failures: list[str] = []
    is_locomotion = category in ("walk", "run")

    # 1. Foot-twist wiggle check on thigh/calf/foot local X
    max_twist_by_bone: dict[str, float] = {}
    max_step_by_bone: dict[str, float] = {}
    for bone in LEG_TWIST_BONES:
        vals = leg_twist_x_series.get(bone, [])
        if not vals:
            failures.append(f"missing local-X twist samples for {bone}")
            continue
        max_abs = max(abs(v) for v in vals)
        max_step = max((abs(b - a) for a, b in zip(vals, vals[1:])), default=0.0)
        max_twist_by_bone[bone] = round(max_abs, 2)
        max_step_by_bone[bone] = round(max_step, 2)

        if bone.startswith("calf_") and max_abs > th.max_calf_twist_x_deg:
            failures.append(
                f"{bone} local-X twist {max_abs:.1f}deg exceeds {th.max_calf_twist_x_deg:.1f}deg"
            )
        elif is_locomotion and bone.startswith("thigh_") and max_abs > th.max_locomotion_thigh_twist_x_deg:
            failures.append(
                f"{bone} locomotion local-X twist {max_abs:.1f}deg exceeds {th.max_locomotion_thigh_twist_x_deg:.1f}deg"
            )
        elif is_locomotion and bone.startswith("foot_") and max_abs > th.max_locomotion_foot_twist_x_deg:
            failures.append(
                f"{bone} locomotion local-X twist {max_abs:.1f}deg exceeds {th.max_locomotion_foot_twist_x_deg:.1f}deg"
            )
        elif max_abs > th.max_any_leg_twist_x_deg:
            failures.append(
                f"{bone} local-X twist {max_abs:.1f}deg exceeds {th.max_any_leg_twist_x_deg:.1f}deg"
            )

        if max_step > th.max_leg_twist_x_step_deg:
            failures.append(
                f"{bone} local-X frame wiggle {max_step:.1f}deg/frame exceeds {th.max_leg_twist_x_step_deg:.1f}deg"
            )

    # 2. Backward-only knee bend on calf local Y (negative Y bends backward)
    calf_y_bounds: dict[str, list[float]] = {}
    for bone in CALF_BONES:
        vals = calf_y_series.get(bone, [])
        if not vals:
            failures.append(f"missing calf local-Y samples for {bone}")
            continue
        lo, hi = min(vals), max(vals)
        calf_y_bounds[bone] = [round(lo, 2), round(hi, 2)]
        if hi > th.max_calf_forward_y_deg:
            failures.append(
                f"{bone} forward knee hyperextension local-Y={hi:+.1f}deg exceeds {th.max_calf_forward_y_deg:+.1f}deg"
            )

    # 3. Both arms lowered out of T-pose (catches mirror-arm-up bug)
    arm_drop_summary: dict[str, dict[str, float]] = {}
    for side in ("l", "r"):
        drops = arm_drop_z_series.get(side, [])
        ua_zs = upperarm_local_z_series.get(side, [])
        if not drops or not ua_zs:
            failures.append(f"missing arm drop samples for side {side}")
            continue
        min_drop = min(drops)
        med_drop = statistics.median(drops)
        min_ua_z = min(ua_zs)
        arm_drop_summary[side] = {
            "min_elbow_dz_m": round(min_drop, 4),
            "median_elbow_dz_m": round(med_drop, 4),
            "min_upperarm_local_z_rad": round(min_ua_z, 3),
        }
        if min_drop > th.max_arm_min_drop_z:
            failures.append(
                f"arm_{side} never lowers out of T-pose (min elbow dz={min_drop:+.3f}m > {th.max_arm_min_drop_z:+.3f}m)"
            )
        if med_drop > th.max_arm_median_drop_z:
            failures.append(
                f"arm_{side} stays raised above T-pose (median elbow dz={med_drop:+.3f}m > {th.max_arm_median_drop_z:+.3f}m)"
            )
        if min_ua_z > th.max_upperarm_min_z_rad:
            failures.append(
                f"upperarm_{side} local Z never reaches negative drop ({min_ua_z:+.3f}rad > {th.max_upperarm_min_z_rad:+.3f}rad)"
            )

    # 4. Clean ground contact (feet near z=0)
    if not min_foot_z_per_frame:
        failures.append("missing foot ground-contact samples")
        foot_z_min = float("nan")
        foot_z_max = float("nan")
    else:
        foot_z_min = min(min_foot_z_per_frame)
        foot_z_max = max(min_foot_z_per_frame)
        if foot_z_min < th.min_foot_ground_z or foot_z_min > th.max_foot_ground_z:
            failures.append(
                f"ground contact foot min Z={foot_z_min:+.4f}m outside [{th.min_foot_ground_z:+.2f}, {th.max_foot_ground_z:+.2f}]m"
            )
        if foot_z_max > th.max_foot_frame_z:
            failures.append(
                f"foot drift max frame-min Z={foot_z_max:+.4f}m exceeds {th.max_foot_frame_z:+.2f}m"
            )

    return {
        "motion": motion_name,
        "passed": len(failures) == 0,
        "failures": failures,
        "metrics": {
            "max_leg_twist_x_deg": max_twist_by_bone,
            "max_leg_twist_x_step_deg": max_step_by_bone,
            "calf_local_y_deg": calf_y_bounds,
            "arms": arm_drop_summary,
            "foot_min_z_m": round(foot_z_min, 4) if not math.isnan(foot_z_min) else None,
            "foot_max_frame_min_z_m": round(foot_z_max, 4) if not math.isnan(foot_z_max) else None,
        },
    }


def inspect_glb_header(path: str) -> dict[str, Any]:
    """Read binary glTF 2.0 header and JSON chunk metadata without external dependencies."""
    file_size = os.path.getsize(path)
    with open(path, "rb") as f:
        header = f.read(12)
        if len(header) < 12:
            raise ValueError(f"{path}: truncated GLB header")
        magic, version, total_length = struct.unpack("<4sII", header)
        if magic != b"glTF":
            raise ValueError(f"{path}: invalid GLB magic {magic!r}")
        if version != 2:
            raise ValueError(f"{path}: unsupported glTF version {version}")
        chunk_hdr = f.read(8)
        chunk_len, chunk_type = struct.unpack("<I4s", chunk_hdr)
        if chunk_type != b"JSON":
            raise ValueError(f"{path}: first chunk is not JSON ({chunk_type!r})")
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))

    animations = gltf.get("animations", [])
    anim_names = [a.get("name", "") for a in animations]
    duration = 0.0
    start_time = None
    channel_count = 0
    if animations:
        a0 = animations[0]
        channel_count = len(a0.get("channels", []))
        samplers = a0.get("samplers", [])
        accessors = gltf.get("accessors", [])
        for s in samplers:
            acc = accessors[s["input"]]
            if "min" in acc and acc["min"]:
                lo = float(acc["min"][0])
                start_time = lo if start_time is None else min(start_time, lo)
            if "max" in acc and acc["max"]:
                duration = max(duration, float(acc["max"][0]))

    return {
        "file_size": file_size,
        "glb_length": total_length,
        "node_count": len(gltf.get("nodes", [])),
        "mesh_count": len(gltf.get("meshes", [])),
        "animation_count": len(animations),
        "animation_names": anim_names,
        "channel_count": channel_count,
        "start_time_s": round(start_time, 4) if start_time is not None else 0.0,
        "duration_s": round(duration, 4),
    }


def build_manifest(
    clips: list[dict[str, Any]],
    blender_version: str,
    variants: list[str],
    variant_tokens: dict[str, int],
) -> dict[str, Any]:
    """Assemble top-level manifest.json payload."""
    passed = sum(1 for c in clips if c.get("qa_passed"))
    failed = len(clips) - passed
    motions = sorted({c["motion"] for c in clips})
    return {
        "schema_version": "1.0",
        "generator": "meebits-kit/scripts/bake_motions_glb.py",
        "blender_version": blender_version,
        "coordinate_system": "glTF 2.0 right-handed Y-up, metres, baked in place",
        "variants": list(variants),
        "reference_tokens": {v: variant_tokens[v] for v in variants if v in variant_tokens},
        "motion_count": len(motions),
        "clip_count": len(clips),
        "qa_summary": {
            "passed": passed,
            "failed": failed,
            "all_passed": failed == 0,
        },
        "clips": clips,
    }


# ---------------------------------------------------------------------------
# Blender-only runtime helpers (imported lazily when executed inside Blender)
# ---------------------------------------------------------------------------

def _repo_root() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def _import_kit():
    blender_dir = os.path.join(_repo_root(), "blender")
    if blender_dir not in sys.path:
        sys.path.insert(0, blender_dir)
    from meebits_kit import core, look, motion  # noqa: E402
    return core, look, motion


def sample_rig_qa(rig, motion_name: str, category: str, frame_start: int, frame_end: int) -> dict[str, Any]:
    """Sample pose bones across all frames on an active Blender rig and run rig QA."""
    import bpy

    scene = bpy.context.scene
    leg_twist_x: dict[str, list[float]] = {b: [] for b in LEG_TWIST_BONES}
    calf_y: dict[str, list[float]] = {b: [] for b in CALF_BONES}
    arm_drop_z: dict[str, list[float]] = {"l": [], "r": []}
    upperarm_local_z: dict[str, list[float]] = {"l": [], "r": []}
    min_foot_z: list[float] = []

    mw = rig.matrix_world
    for fr in range(frame_start, frame_end + 1):
        scene.frame_set(fr)
        for bn in LEG_TWIST_BONES:
            q = rig.pose.bones[bn].matrix_basis.to_quaternion()
            leg_twist_x[bn].append(quat_twist_x_deg(q.w, q.x))
            if bn in calf_y:
                e = q.to_euler("YXZ")
                calf_y[bn].append(math.degrees(e.y))

        for side in ("l", "r"):
            sh = (mw @ rig.pose.bones[f"upperarm_{side}"].head).z
            el = (mw @ rig.pose.bones[f"lowerarm_{side}"].head).z
            arm_drop_z[side].append(el - sh)
            ua_e = rig.pose.bones[f"upperarm_{side}"].matrix_basis.to_euler("XYZ")
            upperarm_local_z[side].append(ua_e.z)

        frame_low = min((mw @ rig.pose.bones[bn].head).z for bn in FOOT_CONTACT_BONES if bn in rig.pose.bones)
        min_foot_z.append(frame_low)

    return evaluate_rig_qa_metrics(
        motion_name=motion_name,
        category=category,
        leg_twist_x_series=leg_twist_x,
        calf_y_series=calf_y,
        arm_drop_z_series=arm_drop_z,
        upperarm_local_z_series=upperarm_local_z,
        min_foot_z_per_frame=min_foot_z,
    )


def _export_armature_glb(rig, out_path: str) -> None:
    """Export only the selected armature and its single active action as a lightweight GLB."""
    import bpy

    for obj in list(bpy.context.selected_objects):
        obj.select_set(False)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        use_selection=True,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_anim_single_armature=True,
        export_anim_slide_to_zero=True,
        export_bake_animation=True,
        export_force_sampling=True,
        export_frame_step=1,
        export_optimize_animation_size=True,
        export_optimize_animation_keep_anim_armature=False,
        export_def_bones=False,
        export_rest_position_armature=True,
        export_yup=True,
    )


def verify_glb_reimport(glb_path: str, motion_name: str, category: str, fps: int) -> dict[str, Any]:
    """Re-import an exported GLB into a clean Blender scene and re-run rig QA on it."""
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = fps
    bpy.context.scene.render.fps_base = 1.0
    bpy.ops.import_scene.gltf(filepath=glb_path)
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    if arm is None:
        return {"motion": motion_name, "passed": False, "failures": ["re-imported GLB has no armature"], "metrics": {}}
    action = arm.animation_data.action if arm.animation_data else None
    if action is None:
        return {"motion": motion_name, "passed": False, "failures": ["re-imported GLB has no action"], "metrics": {}}
    f0, f1 = int(round(action.frame_range[0])), int(round(action.frame_range[1]))
    return sample_rig_qa(arm, motion_name, category, f0, f1)


def bake_batch(
    output_dir: str,
    variants: list[str],
    motion_names: list[str],
    variant_tokens: dict[str, int],
    verify_reimport: bool = False,
) -> dict[str, Any]:
    """Bake all requested (variant x motion) pairs to GLB and write manifest.json."""
    import bpy

    core, _, motion = _import_kit()
    os.makedirs(output_dir, exist_ok=True)
    clips: list[dict[str, Any]] = []

    for variant in variants:
        token = variant_tokens[variant]
        bpy.ops.wm.read_factory_settings(use_empty=True)
        rig = core.load(token, "T_POSE")
        detected = motion.body_type(rig)
        if detected != variant:
            raise RuntimeError(
                f"Token {token:05d} resolved to skeleton '{detected}', expected '{variant}'"
            )

        # Anchor origin cleanly at world (0, 0, 0) and strip meshes for lightweight clip export.
        rig.location = (0.0, 0.0, 0.0)
        rig.name = f"Meebit_{variant}"
        rig.data.name = f"Meebit_{variant}"
        for obj in list(bpy.data.objects):
            if obj != rig:
                bpy.data.objects.remove(obj, do_unlink=True)
        bpy.context.view_layer.update()

        bone_count = len(rig.data.bones)
        variant_dir = os.path.join(output_dir, variant)
        os.makedirs(variant_dir, exist_ok=True)

        for mname in motion_names:
            # Remove any previous actions so only this single clip is exported.
            if rig.animation_data:
                rig.animation_data.action = None
            for act in list(bpy.data.actions):
                bpy.data.actions.remove(act)

            clip_json = motion.load(mname)
            fps = int(clip_json.get("fps", 30))
            category = clip_json.get("category", mname.rstrip("0123456789"))
            loop = bool(clip_json.get("loop", True))
            travel = bool(clip_json.get("travel", False))
            type_data = clip_json["types"][variant]
            frame_count = len(type_data["frames"])
            speed_mps = float(type_data.get("speed", 0.0))

            action = motion.apply(rig, mname, move=False, body=variant, start=1)
            action.name = mname

            qa = sample_rig_qa(rig, mname, category, 1, frame_count)

            out_path = os.path.join(variant_dir, f"{mname}.glb")
            _export_armature_glb(rig, out_path)
            glb_info = inspect_glb_header(out_path)

            if glb_info["animation_count"] != 1 or glb_info["animation_names"][0] != mname:
                qa["passed"] = False
                qa["failures"].append(
                    f"expected 1 GLB animation named {mname!r}, got {glb_info['animation_names']!r}"
                )

            duration = round((frame_count - 1) / fps, 4) if frame_count > 1 else 0.0
            rel_file = f"{variant}/{mname}.glb"
            clips.append({
                "variant": variant,
                "motion": mname,
                "category": category,
                "file": rel_file,
                "duration": duration,
                "fps": fps,
                "frame_count": frame_count,
                "bone_count": bone_count,
                "loop": loop,
                "travel": travel,
                "speed_mps": speed_mps,
                "file_size": glb_info["file_size"],
                "channel_count": glb_info["channel_count"],
                "qa_passed": qa["passed"],
                "qa": qa,
            })
            status = "PASS" if qa["passed"] else f"FAIL ({'; '.join(qa['failures'])})"
            print(
                f"[{variant:7s}] {mname:10s} frames={frame_count:3d} dur={duration:5.2f}s "
                f"bones={bone_count} size={glb_info['file_size']:6d}B  QA={status}"
            )

    if verify_reimport:
        print("Running post-export GLB re-import QA verification...")
        for entry in clips:
            glb_path = os.path.join(output_dir, entry["file"])
            re_qa = verify_glb_reimport(glb_path, entry["motion"], entry["category"], entry["fps"])
            if not re_qa["passed"]:
                entry["qa_passed"] = False
                entry["qa"]["passed"] = False
                entry["qa"]["failures"].extend([f"reimport: {f}" for f in re_qa["failures"]])
                print(f"  REIMPORT FAIL {entry['file']}: {re_qa['failures']}")

    manifest = build_manifest(
        clips=clips,
        blender_version=bpy.app.version_string,
        variants=variants,
        variant_tokens=variant_tokens,
    )
    manifest_path = os.path.join(output_dir, "manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    print(
        f"Wrote {manifest_path} ({manifest['clip_count']} clips, "
        f"QA passed={manifest['qa_summary']['passed']}/{manifest['clip_count']})"
    )
    return manifest


def _enable_cycles_optix(scene) -> str:
    """Configure Cycles on GPU using OPTIX (with CUDA fallback) and OpenImageDenoise."""
    import bpy

    scene.render.engine = "CYCLES"
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except TypeError:
        pass

    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "METAL", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = backend
        except TypeError:
            continue
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == backend]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == backend
            scene.cycles.device = "GPU"
            return backend
    prefs.compute_device_type = "NONE"
    scene.cycles.device = "CPU"
    return "CPU"


def _pick_showcase_frame(rig, motion_name: str, frame_start: int, frame_end: int) -> int:
    """Choose a visually expressive frame for the contact sheet (peak knee bend or wave)."""
    import bpy

    scene = bpy.context.scene
    if motion_name.startswith(("walk", "run")):
        best_fr = (frame_start + frame_end) // 2
        best_bend = 0.0
        for fr in range(frame_start, frame_end + 1):
            scene.frame_set(fr)
            bend_l = abs(math.degrees(rig.pose.bones["calf_l"].matrix_basis.to_euler("YXZ").y))
            bend_r = abs(math.degrees(rig.pose.bones["calf_r"].matrix_basis.to_euler("YXZ").y))
            peak = max(bend_l, bend_r)
            if peak > best_bend:
                best_bend = peak
                best_fr = fr
        return best_fr
    if motion_name.startswith("greet"):
        best_fr = (frame_start + frame_end) // 2
        best_hand_z = -999.0
        mw = rig.matrix_world
        for fr in range(frame_start, frame_end + 1):
            scene.frame_set(fr)
            hz = max(
                (mw @ rig.pose.bones["hand_l"].head).z,
                (mw @ rig.pose.bones["hand_r"].head).z,
            )
            if hz > best_hand_z:
                best_hand_z = hz
                best_fr = fr
        return best_fr
    return (frame_start + frame_end) // 2


def _aim_camera(cam, eye, target) -> None:
    from mathutils import Vector

    cam.location = Vector(eye)
    direction = Vector(target) - Vector(eye)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam.data.shift_x = 0.0
    cam.data.shift_y = 0.0


def _compose_contact_sheet_blender(panel_specs: list[tuple[str, str]], out_path: str) -> None:
    """Pure-Blender numpy fallback to stitch panels into a 2-column PNG without Pillow."""
    import bpy
    import numpy as np

    cols = 2
    rows = (len(panel_specs) + cols - 1) // cols
    loaded = []
    try:
        for _, path in panel_specs:
            im = bpy.data.images.load(path, check_existing=False)
            w, h = im.size[0], im.size[1]
            arr = np.empty(w * h * 4, dtype=np.float32)
            im.pixels.foreach_get(arr)
            loaded.append((im, arr.reshape((h, w, 4))))

        ph, pw = loaded[0][1].shape[0], loaded[0][1].shape[1]
        pad = 16
        canvas_w = cols * pw + (cols + 1) * pad
        canvas_h = rows * ph + (rows + 1) * pad
        canvas = np.empty((canvas_h, canvas_w, 4), dtype=np.float32)
        canvas[:, :, 0:3] = 0.094
        canvas[:, :, 3] = 1.0

        for idx, (_, arr) in enumerate(loaded):
            r, c = divmod(idx, cols)
            x0 = pad + c * (pw + pad)
            # Blender images are stored bottom-up, so row 0 goes at the top of the canvas.
            y0 = canvas_h - pad - (r + 1) * ph - r * pad
            canvas[y0:y0 + ph, x0:x0 + pw, :] = arr

        out_img = bpy.data.images.new(
            "bailey_contact_sheet", width=canvas_w, height=canvas_h, alpha=False
        )
        try:
            out_img.pixels.foreach_set(canvas.ravel())
            out_img.filepath_raw = out_path
            out_img.file_format = "PNG"
            out_img.save()
        finally:
            bpy.data.images.remove(out_img)
    finally:
        for im, _ in loaded:
            bpy.data.images.remove(im)


def _compose_contact_sheet(panel_specs: list[tuple[str, str]], out_path: str) -> None:
    """Stitch rendered (label, png_path) panels into a 2-column labeled contact sheet PNG."""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    helper = r"""
import json, sys
from PIL import Image, ImageDraw, ImageFont

specs = json.loads(sys.argv[1])
out_path = sys.argv[2]
cols = 2
rows = (len(specs) + cols - 1) // cols
imgs = [(label, Image.open(p).convert("RGB")) for label, p in specs]
pw, ph = imgs[0][1].size
pad = 16
header_h = 56
label_h = 34
canvas_w = cols * pw + (cols + 1) * pad
canvas_h = header_h + rows * (ph + label_h) + (rows + 1) * pad
canvas = Image.new("RGB", (canvas_w, canvas_h), (24, 24, 28))
draw = ImageDraw.Draw(canvas)
try:
    font_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    font_label = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 16)
except OSError:
    font_title = ImageFont.load_default()
    font_label = ImageFont.load_default()

draw.text((pad, 16), "Meebits Kit | Bailey Motions Rig QA Contact Sheet (Front + Side Profile, Cycles OPTIX)", fill=(242, 242, 245), font=font_title)
for idx, (label, im) in enumerate(imgs):
    r, c = divmod(idx, cols)
    x = pad + c * (pw + pad)
    y = header_h + pad + r * (ph + label_h + pad)
    draw.rectangle([x, y, x + pw, y + label_h], fill=(38, 40, 46))
    draw.text((x + 12, y + 8), label, fill=(235, 238, 245), font=font_label)
    canvas.paste(im, (x, y + label_h))
canvas.save(out_path, "PNG")
"""
    for py_bin in ("/opt/meebco-venv/bin/python", "python3"):
        if py_bin.startswith("/") and not os.path.exists(py_bin):
            continue
        res = subprocess.run(
            [py_bin, "-c", helper, json.dumps(panel_specs), out_path],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            return
    _compose_contact_sheet_blender(panel_specs, out_path)


def render_contact_sheet(
    out_path: str,
    token: int = DEFAULT_VARIANT_TOKENS["male"],
    clips: tuple[str, ...] = CONTACT_SHEET_CLIPS,
    samples: int = 48,
    panel_size: tuple[int, int] = (540, 640),
) -> str:
    """Render a T4 Cycles OPTIX front + side-profile contact sheet of key clips."""
    import bpy

    core, look, motion = _import_kit()
    tmpdir = tempfile.mkdtemp(prefix="bailey_qa_panels_")
    panels: list[tuple[str, str]] = []

    bpy.ops.wm.read_factory_settings(use_empty=True)
    rig = core.load(token, "T_POSE")
    look.apply(bpy.context.scene, panel_size)
    scene = bpy.context.scene
    backend = _enable_cycles_optix(scene)
    scene.cycles.samples = samples
    scene.render.image_settings.file_format = "PNG"
    cam = scene.camera
    cam.data.lens = 50.0
    print(f"Rendering contact sheet via Cycles {backend} (samples={samples}, panel={panel_size})")

    body = motion.body_type(rig)
    target = (0.0, 0.0, 0.84)
    views = (
        ("Front", (0.0, -3.15, 0.90)),
        ("Side Profile", (3.15, 0.0, 0.90)),
    )

    try:
        for mname in clips:
            if rig.animation_data:
                rig.animation_data.action = None
            for act in list(bpy.data.actions):
                bpy.data.actions.remove(act)

            clip_json = motion.load(mname)
            frame_count = len(clip_json["types"][body]["frames"])
            motion.apply(rig, mname, move=False, body=body, start=1)
            fr = _pick_showcase_frame(rig, mname, 1, frame_count)
            scene.frame_set(fr)
            bpy.context.view_layer.update()

            for view_name, eye in views:
                _aim_camera(cam, eye, target)
                panel_path = os.path.join(tmpdir, f"{mname}_{view_name.lower().replace(' ', '_')}.png")
                scene.render.filepath = panel_path
                bpy.ops.render.render(write_still=True)
                panels.append((f"{mname} (frame {fr}/{frame_count}) | {view_name}", panel_path))

        _compose_contact_sheet(panels, out_path)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    print(f"Wrote contact sheet {out_path}")
    return out_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        prog="bake_motions_glb.py",
        description="Batch-bake Bailey's 23 Meebit motions to lightweight game-ready GLB clips.",
    )
    ap.add_argument(
        "-o", "--output-dir",
        required=True,
        help="Output directory for <variant>/<motion>.glb clips and manifest.json",
    )
    ap.add_argument(
        "--variants",
        default=",".join(VARIANTS),
        help="Comma-separated skeleton variants to bake (default: male,female,visitor)",
    )
    ap.add_argument(
        "--motions",
        default="all",
        help="Comma-separated motion names or 'all' for all 23 Bailey motions (default: all)",
    )
    ap.add_argument("--male-token", type=int, default=DEFAULT_VARIANT_TOKENS["male"])
    ap.add_argument("--female-token", type=int, default=DEFAULT_VARIANT_TOKENS["female"])
    ap.add_argument("--visitor-token", type=int, default=DEFAULT_VARIANT_TOKENS["visitor"])
    ap.add_argument(
        "--verify-reimport",
        action="store_true",
        help="Re-import every baked GLB into a clean Blender scene and re-run rig QA",
    )
    ap.add_argument(
        "--no-fail-qa",
        action="store_true",
        help="Do not exit non-zero when a rig QA check fails",
    )
    ap.add_argument(
        "--contact-sheet",
        help="Optional PNG path to render Cycles OPTIX front + side-profile rig QA contact sheet",
    )
    ap.add_argument(
        "--contact-sheet-samples",
        type=int,
        default=48,
        help="Cycles sample count per contact-sheet panel (default: 48)",
    )
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parse_args(argv)

    _, _, motion = _import_kit()
    variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    for v in variants:
        if v not in VARIANTS:
            raise SystemExit(f"Unknown skeleton variant {v!r}; expected one of {VARIANTS}")

    all_motions = motion.names()
    if args.motions.strip().lower() == "all":
        motion_names = all_motions
    else:
        motion_names = [m.strip() for m in args.motions.split(",") if m.strip()]
        unknown = [m for m in motion_names if m not in all_motions]
        if unknown:
            raise SystemExit(f"Unknown motions: {unknown}")

    variant_tokens = {
        "male": args.male_token,
        "female": args.female_token,
        "visitor": args.visitor_token,
    }

    manifest = bake_batch(
        output_dir=os.path.abspath(args.output_dir),
        variants=variants,
        motion_names=motion_names,
        variant_tokens=variant_tokens,
        verify_reimport=args.verify_reimport,
    )

    if args.contact_sheet:
        render_contact_sheet(
            out_path=os.path.abspath(args.contact_sheet),
            token=variant_tokens["male"],
            samples=args.contact_sheet_samples,
        )

    if not args.no_fail_qa and not manifest["qa_summary"]["all_passed"]:
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit(1)
