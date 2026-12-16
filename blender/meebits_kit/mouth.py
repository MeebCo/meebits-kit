"""Bailey's MeebMouth for Blender 5.2+. Intended for Human Meebits only.

Use a Human Meebit you own or one explicitly made available for public use.
Public use is noncommercial. The kit gives you no commercial rights to a
Meebit you don't own. See the Meebits NFT License Terms in the README.
"""
import json
import math
from pathlib import Path

import bpy

from . import core

GROUP = "MeebMouth"
ASSET = Path(__file__).parent / "assets" / "MeebMouth.blend"
SHAPES = dict(A=0, B=1, C=2, D=3, E=4, F=5, G=6, H=7, X=0)


def head_of(rig):
    heads = [o for o in core.meshes_of(rig) if "_head_" in o.name.lower()]
    if len(heads) != 1:
        raise core.MeebitError("Select a rig with one head loaded by Meebits Kit")
    return heads[0]


def _group():
    group = next((g for g in bpy.data.node_groups if g.get("meebits_kit_mouth") == 1), None)
    if group is None:
        if not ASSET.is_file():
            raise core.MeebitError("Missing MeebMouth.blend. Reinstall the complete Meebits Kit zip")
        with bpy.data.libraries.load(str(ASSET), link=False) as (src, dst):
            if GROUP not in src.node_groups:
                raise core.MeebitError("Missing MeebMouth node group")
            dst.node_groups = [GROUP]
        group = dst.node_groups[0]
        group["meebits_kit_mouth"] = 1
    return group


def _on_head(obj):
    # glTF creates groups for the whole skeleton on every mesh. Check the
    # actual weights so even a shirt with an empty head group stays separate.
    bone = obj.vertex_groups.get("head")
    return (bone is not None and len(obj.data.vertices) > 0 and
            all(any(w.group == bone.index and w.weight > 0.999 for w in vertex.groups)
                for vertex in obj.data.vertices))


def socket(mod, name):
    for item in mod.node_group.interface.items_tree:
        if item.name == name and getattr(item, "in_out", None) == "INPUT":
            return getattr(mod.properties.inputs, item.identifier)
    raise core.MeebitError(f"Missing MeebMouth input {name}")


def set_input(mod, name, value):
    """Set a named input on the head modifier."""
    socket(mod, name).value = value
    mod.id_data.update_tag()


def existing(rig):
    for obj in core.meshes_of(rig):
        for mod in obj.modifiers:
            if mod.type == "NODES" and mod.node_group and mod.node_group.get("meebits_kit_mouth"):
                return mod
    return None


def add(rig):
    """Enable automatic speech and blinks on a Human Meebit, or return its existing modifier."""
    if bpy.app.version < (5, 2, 0):
        raise core.MeebitError("MeebMouth needs Blender 5.2 or newer")
    head = head_of(rig)
    mod = existing(rig)
    if mod:
        return mod
    accessories = [o for o in core.meshes_of(rig) if o != head and _on_head(o)]
    low = any("_jaw_" in o.name.lower() and "stubble" not in o.name.lower()
              and "medicalmask" not in o.name.lower() for o in accessories)
    group = _group()
    mod = head.modifiers.new(GROUP, "NODES")
    mod.node_group = group
    head.modifiers.move(len(head.modifiers) - 1, 0)
    for name, value in {
        "Weight Group": "head", "Head Type": "Female" if "female" in head.name.lower() else "Male",
        "Mouth Position": "Low" if low else "High", "Mouth Scale": 1.0,
        "Character Seed": int(rig["meebit_token"]), "Cut Accessories": False,
        "Eye Darts": 0.0, "Eye Follow": 0.0, "Look Influence": 0.0,
        "Blink Mode": "Auto", "Mouth Mode": "Auto-Talk",
        "Smooth Viseme Index": False, "Head Motion": "Off",
    }.items():
        set_input(mod, name, value)

    # The head should be opaque even when the GLB has an alpha input.
    for slot in head.material_slots:
        material = slot.material
        if not material or not material.node_tree:
            continue
        if material.users > 1:
            slot.link = "OBJECT"
            slot.material = material.copy()
            material = slot.material
        for node in material.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                alpha = node.inputs["Alpha"]
                for link in list(alpha.links):
                    material.node_tree.links.remove(link)
                alpha.default_value = 1.0
    if accessories:
        # The nodes draw these meshes before the head's armature runs.
        # Hide the originals in both views and avoid applying the pose twice.
        coll = bpy.data.collections.new(f"{head.name} face accessories")
        for obj in accessories:
            coll.objects.link(obj)
            for arm in obj.modifiers:
                if arm.type == "ARMATURE":
                    arm.show_viewport = arm.show_render = False
            obj.hide_set(True)
            obj.hide_render = True
        set_input(mod, "Face Accessories", coll)
    if hasattr(head, "cycles"):
        head.cycles.use_deform_motion = False
    return mod


def cue_frames(data, fps, start):
    """Map Rhubarb's seconds to steps, including rest before, between and after lines."""
    cues = data.get("mouthCues") if isinstance(data, dict) else data
    if not isinstance(cues, list) or not cues:
        raise core.MeebitError("Expected a Rhubarb JSON file with a nonempty mouthCues list")
    keys = {start - 1: 0}
    previous = 0.0
    for i, cue in enumerate(cues, 1):
        try:
            a, b, shape = cue["start"], cue["end"], SHAPES[cue["value"]]
            if not (math.isfinite(a) and math.isfinite(b) and previous <= a < b):
                raise ValueError
            keys[start + round(a * fps)] = shape
            keys[start + round(b * fps)] = 0
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            raise core.MeebitError(f"Invalid Rhubarb cue {i}. Check times and A to H or X") from exc
        previous = b
    return sorted(keys.items())


def lip_sync(rig, data, start=1):
    """Set a Human's Viseme Index from Rhubarb JSON. Times are relative to frame start."""
    scene = bpy.context.scene
    keys = cue_frames(data, scene.render.fps / scene.render.fps_base, start)
    mod = add(rig)
    head = mod.id_data
    index = socket(mod, "Viseme Index")
    path = index.path_from_id("value")
    anim = head.animation_data
    if anim and anim.action:
        if anim.action.users > 1 and anim.action_slot:
            slot_id = anim.action_slot.identifier
            anim.action = anim.action.copy()
            anim.action_slot = next(s for s in anim.action.slots if s.identifier == slot_id)
        # Replace only the mouth track. Leave expressions and body motion alone.
        for layer in anim.action.layers:
            for strip in layer.strips:
                bag = strip.channelbag(anim.action_slot) if anim.action_slot else None
                if bag:
                    curve = bag.fcurves.find(path)
                    if curve:
                        bag.fcurves.remove(curve)
    set_input(mod, "Mouth Mode", "Viseme Index")
    for frame, shape in keys:
        index.value = shape
        if not index.keyframe_insert("value", frame=frame):
            raise core.MeebitError("Could not key the head. Check the active action and its locks")
    anim = head.animation_data
    for layer in anim.action.layers:
        for strip in layer.strips:
            bag = strip.channelbag(anim.action_slot)
            curve = bag.fcurves.find(path) if bag else None
            if curve:
                for key in curve.keyframe_points:
                    key.interpolation = "CONSTANT"
    scene.frame_set(scene.frame_current)
    return mod


def read_cues(path):
    try:
        return json.loads(Path(bpy.path.abspath(path)).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise core.MeebitError(f"Cannot read Rhubarb JSON: {exc}") from exc
