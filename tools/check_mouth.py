"""Blender 5.2+ smoke test. Without arguments, only the library and cues are checked.

blender -b --factory-startup --python-exit-code 1 --python tools/check_mouth.py
Optionally add --online-mode before --python and pass -- TOKEN for a Human
Meebit you own or one explicitly made available for noncommercial public use.
"""
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import meebits_kit
from meebits_kit import core, mouth


def check_library():
    with bpy.data.libraries.load(str(mouth.ASSET)) as (src, dst):
        assert "MeebMouth" in src.node_groups and len(src.materials) == 3
        assert not any((src.objects, src.meshes, src.scenes, src.texts, src.images, src.actions))


def check_cues():
    data = mouth.read_cues(str(mouth.ASSET.with_name("meebits.json")))
    assert mouth.cue_frames(data, 24, 1) == [
        (0, 0), (1, 0), (3, 1), (6, 0), (8, 2), (10, 1), (13, 0), (19, 0)]
    line = [{"start": i, "end": i + 1, "value": v} for i, v in enumerate("ABCDEFGHX")]
    keys = mouth.cue_frames(line, 30, 11)
    assert keys[1:-1] == [(11 + i * 30, v) for i, v in enumerate([0, 1, 2, 3, 4, 5, 6, 7, 0])]
    assert mouth.cue_frames(line[:1], 24, 8)[-1] == (32, 0)
    for bad in ([], [{}], [{"value": "D", "start": 2, "end": 1}], line + line):
        try:
            mouth.cue_frames(bad, 24, 1)
        except core.MeebitError:
            continue
        raise AssertionError("Invalid cue accepted")


def check_human(token):
    rig = core.load(token)
    bpy.context.scene.render.fps = 24
    assert bpy.ops.meebits.mouth() == {"FINISHED"}
    mod = mouth.existing(rig)
    assert mouth.add(rig) == mod and mod.id_data.modifiers[0] == mod
    assert mouth.socket(mod, "Blink Mode").value == "Auto"
    assert mouth.socket(mod, "Eye Darts").value == 0
    for start in (5, 1):
        assert bpy.ops.meebits.lip_sync(
            filepath=str(mouth.ASSET.with_name("meebits.json")), start=start) == {"FINISHED"}
        for frame, v in enumerate([0, 0, 1, 1, 1, 0, 0, 2, 2, 1, 1, 1, 0], start):
            bpy.context.scene.frame_set(frame)
            assert mouth.socket(mod, "Viseme Index").value == v
            obj = mod.id_data.evaluated_get(bpy.context.evaluated_depsgraph_get())
            mesh = obj.to_mesh()
            try:
                teeth = any(mesh.materials[p.material_index] and
                            mesh.materials[p.material_index].name.startswith("MeebitMouth_Teeth")
                            for p in mesh.polygons)
                assert teeth == bool(v)
            finally:
                obj.to_mesh_clear()


meebits_kit.register()
try:
    check_library()
    check_cues()
    if "--" in sys.argv:
        for arg in sys.argv[sys.argv.index("--") + 1:]:
            check_human(int(arg))
finally:
    meebits_kit.unregister()
print("MeebMouth checks passed")
