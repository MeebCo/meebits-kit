import json
import math
import os
import runpy
import shutil
import struct
import subprocess
import sys
from argparse import Namespace
from copy import deepcopy
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
MOTIONS = ROOT / "blender" / "meebits_kit" / "motions"
ARCHIVE = Path("/tmp/anim_hub_fbx")
BLENDER = Path("/usr/local/bin/blender")
SAMPLES = [
    (ARCHIVE / "01_Idles_Standing/anim_idle_arms_crossed_idle_varA_v_001.fbx", "idle_arms_crossed_idle_var_a", 240),
    (ARCHIVE / "04_Locomotion/anim_locomotion_walk_brisk_late_for_class_varA_v_001.fbx",
     "locomotion_walk_brisk_late_for_class_var_a", 40),
]

sys.path.insert(0, str(ROOT))
from scripts import motion_geometry as geo
from scripts import qa_motions as qa


def turn(axis, degrees):
    half = math.radians(degrees) / 2
    return [math.cos(half), *(v * math.sin(half) for v in axis)]


def make_clip(category="03_Transitions", loop=False, name="example"):
    row = {bone: [1., 0., 0., 0.] for bone in geo.BONES}
    row["upperarm_l"] = turn((0, 1, 0), 75)
    row["upperarm_r"] = turn((0, 1, 0), -75)
    row["pelvis_offset"] = [0., 0., 0.]
    return {
        "name": name, "category": category, "fps": 24, "loop": loop, "travel": False, "by": "Test",
        "types": {body: {"speed": 0., "frames": [deepcopy(row) for _ in range(12)]} for body in geo.BODY_TYPES},
    }


def male(clip):
    return clip["types"]["male"]["frames"]


@pytest.mark.parametrize("name", sorted(geo.OFFICIAL))
def test_official_schema(name):
    report = qa.integrity(json.loads((MOTIONS / f"{name}.json").read_text()))
    assert report.errors == []
    assert report.fps == 30
    assert report.frames > 0


def test_normal_motion_passes():
    assert qa.audit(make_clip(loop=True)).status == "PASS"


@pytest.mark.parametrize("field,value", [
    ("upperarm_l", [float("nan"), 0, 0, 0]),
    ("pelvis_offset", [0, float("inf"), 0]),
    ("calf_l", [2, 0, 0, 0]),
])
def test_bad_numeric_channel(field, value):
    clip = make_clip()
    male(clip)[0][field] = value
    assert field in qa.integrity(clip).errors[0]


@pytest.mark.parametrize("fps", [0, -24, 24.0, True, 30])
def test_bad_fps(fps):
    clip = make_clip()
    clip["fps"] = fps
    assert "fps" in qa.integrity(clip).errors[0]


@pytest.mark.parametrize("frames", [[], [{}]])
def test_empty_or_inconsistent_frame_count(frames):
    clip = make_clip()
    clip["types"]["visitor"]["frames"] = frames
    assert "frame count" in " ".join(qa.integrity(clip).errors)


def test_missing_type_and_bone():
    clip = make_clip()
    male(clip)[0].pop("neck_02")
    assert "25 named bones" in qa.integrity(clip).errors[0]
    del clip["types"]["visitor"]
    assert "types" in qa.integrity(clip).errors[0]


def test_locomotion_thigh_x_twist():
    clip = make_clip("04_Locomotion")
    male(clip)[0]["thigh_l"] = turn(geo.leg_axis("thigh", "l"), 70)
    assert any("thigh_l UE X twist" in flag for flag in qa.audit(clip).flags)
    clip["category"] = "01_Idles_Standing"
    assert not any("UE X twist" in flag for flag in qa.audit(clip).flags)


@pytest.mark.parametrize("degrees,flagged", [(35, True), (-60, False)])
def test_knee_bend_direction(degrees, flagged):
    clip = make_clip()
    male(clip)[0]["calf_l"] = turn((-1, 0, 0), degrees)
    assert any("calf_l knee hyperextension" in flag for flag in qa.audit(clip).flags) == flagged


@pytest.mark.parametrize("degrees,expected", [(-75, "mirrored left-arm-up"), (0, "T-pose lock")])
def test_arm_drop(degrees, expected):
    clip = make_clip()
    male(clip)[0]["upperarm_l"] = turn((0, 1, 0), degrees)
    assert qa.audit(clip).flags == []
    for row in male(clip):
        row["upperarm_l"] = turn((0, 1, 0), degrees)
    assert any(expected in flag for flag in qa.audit(clip).flags)


@pytest.mark.parametrize("offset,message", [(.2, "ground float"), (-.2, "ground clipping")])
def test_ground_contact(offset, message):
    clip = make_clip()
    for row in male(clip):
        row["pelvis_offset"][2] = offset
    assert any(message in flag for flag in qa.audit(clip).flags)


def test_fk_uses_leg_rotation_even_when_pelvis_is_unchanged():
    clip = make_clip()
    for row in male(clip):
        for side in "lr":
            for bone in ("thigh", "calf", "foot", "ball"):
                row[f"{bone}_{side}"] = turn((1, 0, 0), -60)
    assert any("ground float" in flag for flag in qa.audit(clip).flags)


@pytest.mark.parametrize("category,name", [
    ("02_Idles_Sitting", "benched"), ("07_Classroom", "example"), ("08_Computer_Coding", "example"),
    ("09_Props", "drinking_seated"),
])
def test_seated_reference_not_standing_floor(category, name):
    clip = make_clip(category, name=name)
    for row in male(clip):
        row["pelvis_offset"][2] = -.16
        for side in "lr":
            row[f"thigh_{side}"] = turn((1, 0, 0), -90)
    assert not any("male:" in flag for flag in qa.audit(clip, seat_height=.34).flags)
    assert any("seat contact drift" in flag for flag in qa.audit(clip, seat_height=.58).flags)
    male(clip)[-1]["pelvis_offset"][2] += .16
    assert any("seat contact drift" in flag for flag in qa.audit(clip).flags)


def test_standing_classroom_checks_ground():
    clip = make_clip("07_Classroom")
    for row in male(clip):
        row["pelvis_offset"][2] = .20
    assert any("ground float" in flag for flag in qa.audit(clip).flags)


def test_loop_seam_and_sign_invariance():
    clip = make_clip("01_Idles_Standing", loop=True)
    male(clip)[-1]["head"] = [-v for v in male(clip)[0]["head"]]
    assert qa.audit(clip).flags == []
    male(clip)[-1]["head"] = turn((0, 0, 1), 80)
    male(clip)[-1]["pelvis_offset"][0] = .22
    flags = qa.audit(clip).flags
    assert any("loop seam: head" in flag for flag in flags)
    assert any("loop seam: pelvis_offset" in flag for flag in flags)
    clip["loop"] = False
    assert not any("loop seam" in flag for flag in qa.audit(clip).flags)


def test_loop_seam_detects_forefoot_jump_below_quaternion_and_pelvis_limits():
    clip = make_clip("04_Locomotion", loop=True)
    rows = male(clip)
    for part in ("thigh", "calf", "foot", "ball"):
        rows[-1][f"{part}_l"] = turn((1, 0, 0), 14)
    flags = list(qa.seam_flags(rows, geo.MALE_LEG))
    assert len(flags) == 1 and "l forefoot FK jumps" in flags[0]
    rows.append(deepcopy(rows[0]))
    assert not list(qa.seam_flags(rows, geo.MALE_LEG))


def test_official_loops_have_no_new_foot_seam_flags():
    for name in geo.OFFICIAL:
        clip = json.loads((MOTIONS / f"{name}.json").read_text())
        if clip["loop"]:
            for body, variant in clip["types"].items():
                flags = qa.seam_flags(variant["frames"], geo.REST_LEG[body])
                assert not any("FK jumps" in flag for flag in flags), (name, body)


def test_cli_strict_and_json_report(tmp_path, capsys):
    clip = make_clip()
    for row in male(clip):
        row["pelvis_offset"][2] = .20
    path, report = tmp_path / "motion.json", tmp_path / "report.json"
    path.write_text(json.dumps(clip))
    assert qa.main([str(path), "--json-out", str(report)]) == 0
    assert json.loads(report.read_text())[0]["status"] == "FAIL"
    assert "ground float" in capsys.readouterr().out
    assert qa.main([str(path), "--strict"]) == 1
    path.write_text("bad JSON")
    assert qa.main([str(path)]) == 1


def test_cli_empty_directory(tmp_path, capsys):
    assert qa.main([str(tmp_path)]) == 1
    assert "no motion JSON files found" in capsys.readouterr().out


@pytest.mark.parametrize("scan_dir", [False, True])
def test_cli_rejects_report_overwriting_motion(tmp_path, capsys, scan_dir):
    path = tmp_path / "motion.json"
    original = json.dumps(make_clip())
    path.write_text(original)
    alias = tmp_path / "alias.json"
    alias.symlink_to(path)
    with pytest.raises(SystemExit) as error:
        qa.main([str(tmp_path if scan_dir else path), "--json-out", str(alias)])
    assert error.value.code == 2
    assert "--json-out would overwrite an input motion" in capsys.readouterr().err
    assert path.read_text() == original


def test_cli_rescan_excludes_existing_report(tmp_path, capsys):
    path, report = tmp_path / "motion.json", tmp_path / "report.json"
    path.write_text(json.dumps(make_clip()))
    for _ in range(2):
        assert qa.main([str(tmp_path), "--json-out", str(report), "--strict"]) == 0
        assert "1 clip(s): 1 PASS, 0 FAIL" in capsys.readouterr().out
        assert [row["path"] for row in json.loads(report.read_text())] == [str(path)]


@pytest.mark.parametrize("loop,travel,expected_loop,expected_travel", [
    (None, False, True, True),
    (False, False, False, False),
    (False, True, False, True),
])
def test_locomotion_travel_default(tmp_path, monkeypatch, loop, travel, expected_loop, expected_travel):
    scripts = ROOT / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    monkeypatch.setitem(sys.modules, "bpy", ModuleType("bpy"))
    converter = runpy.run_path(str(scripts / "import_cascadeur_fbx.py"))
    path = tmp_path / "anim_locomotion_walk_varA_v_001.fbx"
    path.write_bytes(converter["FBX_MAGIC"])
    args = Namespace(input=path, output_dir=tmp_path, name=None, manifest=None,
                     category="04_Locomotion", loop=loop, travel=travel)
    [(_, _, _, result_loop, result_travel)] = converter["inputs"](args)
    assert (result_loop, result_travel) == (expected_loop, expected_travel)


@pytest.mark.parametrize("lap_travel", [0., .3])
def test_missing_cycle_closure_preserves_measured_travel(monkeypatch, lap_travel):
    scripts = ROOT / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    monkeypatch.setitem(sys.modules, "bpy", ModuleType("bpy"))
    converter = runpy.run_path(str(scripts / "import_cascadeur_fbx.py"))
    phases = male(make_clip())[:3]
    for row, y in zip(phases, (0., -.09, -.03)):
        row["pelvis_offset"][1] = y
    rows = [deepcopy(row) for row in phases * 2]
    for row in rows[3:]:
        row["pelvis_offset"][1] -= lap_travel
    closure = converter["closing_sample"]
    assert closure(rows[:3], True) is None  # not enough evidence for a missing endpoint
    assert closure([phases[0]], True) is None
    assert closure([*phases, *phases, phases[0]], True) is None
    closing = closure(rows, True)
    assert closing["pelvis_offset"][1] == pytest.approx(-2 * lap_travel)
    pace = converter["bake_in_place"]([*rows, closing], True)

    rows.append(closing)
    retarget = converter["retarget"]
    variants = retarget(rows, True, False, pace, appended_closure=True)
    assert all(len(v["frames"]) == 7 and v["frames"][0] == v["frames"][-1] for v in variants.values())
    measured = variants["male"]["speed"]
    assert measured == pytest.approx(2.4 if lap_travel else 1.44)
    if lap_travel:
        assert measured * (len(rows) - 1) / 24 == pytest.approx(2 * lap_travel)


def run_blender(*args, env=None):
    result = subprocess.run(
        [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1", *args],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False, timeout=150,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


@pytest.mark.skipif(not BLENDER.exists() or any(not p.is_file() for p, _, _ in SAMPLES),
                    reason="requires Blender 5.2.2 and the two staged Cascadeur FBXs")
def test_cascadeur_converter_and_blender_loader(tmp_path):
    version = subprocess.check_output([str(BLENDER), "--version"], text=True).splitlines()[0]
    if not version.startswith("Blender 5.2.2"):
        pytest.skip(f"requires Blender 5.2.2; found {version}")
    input_dir = tmp_path / "fbx"
    for path, _, _ in SAMPLES:
        copied = input_dir / path.parent.name / path.name
        copied.parent.mkdir(parents=True)
        shutil.copyfile(path, copied)
    output, glbs = tmp_path / "json", tmp_path / "glbs"
    run_blender("--python", "scripts/import_cascadeur_fbx.py", "--", "--input", str(input_dir),
                "--output-dir", str(output), "--glb-dir", str(glbs))
    assert {p.stem for p in output.glob("*.json")} == {name for _, name, _ in SAMPLES}
    for _, name, frames in SAMPLES:
        raw = (output / f"{name}.json").read_text()
        clip = json.loads(raw)
        assert raw == json.dumps(clip, separators=(",", ":"))
        assert clip["fps"] == 24 and clip["loop"] is True
        assert clip["travel"] == name.startswith("locomotion")
        for body in geo.BODY_TYPES:
            assert len(clip["types"][body]["frames"]) == frames
            assert (clip["types"][body]["speed"] > 0) == clip["travel"]
        data = (glbs / f"{name}.glb").read_bytes()
        size, kind = struct.unpack_from("<II", data, 12)
        assert data[:4] == b"glTF" and kind == 0x4E4F534A
        gltf = json.loads(data[20:20 + size])
        assert not gltf.get("meshes")
        assert gltf["animations"][0]["channels"]
    result = subprocess.run(
        [sys.executable, "scripts/qa_motions.py", str(output), "--strict"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "2 clip(s): 2 PASS, 0 FAIL" in result.stdout

    smoke = """
import bpy
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, 'blender')
from meebits_kit import core, motion

official_dir = motion.DIR
motion.DIR = os.environ['MOTION_JSON']
samples = json.loads(os.environ['MOTION_SAMPLES'])
for path, name, frames in samples:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for body, token in zip(('male', 'female', 'visitor'), (17600, 41, 776)):
        if Path(core.cache_dir(), f'{token:05d}.glb').is_file():
            rig = core.load(token, 'T_POSE')
            assert motion.body_type(rig) == body
        else:
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bpy.ops.import_scene.fbx(filepath=path)
            rig = bpy.data.objects['root']
            rig.data.bones['head_old'].name = 'head'
        action = motion.apply(rig, name, body=body)
        assert tuple(action.frame_range) == (1, frames)
        assert bpy.context.scene.render.fps == 24
        curves = [fc for layer in action.layers for strip in layer.strips
                  for fc in strip.channelbag(rig.animation_data.action_slot).fcurves]
        assert {fc.data_path for fc in curves if 'head' in fc.data_path} == {'pose.bones["head"].rotation_quaternion'}
        pelvis = next(fc for fc in curves if fc.data_path == 'pose.bones["pelvis"].location')
        assert [key.co.x for key in pelvis.keyframe_points] == list(range(1, frames + 1))
        print(f'LOADED {name} {body}: {frames} frames @ 24 fps')

motion.DIR = official_dir
motion.load('walk1')
path, converted, _ = samples[1]

def make_rig():
    bpy.ops.import_scene.fbx(filepath=path)
    rig = next(o for o in bpy.context.selected_objects if o.type == 'ARMATURE')
    rig.data.bones['head_old'].name = 'head'
    return rig

for names in (('walk1', converted), (converted, 'walk1')):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rigs = (make_rig(), make_rig())
    scene = bpy.context.scene
    actions = [motion.apply(rig, name, body='male', start=start)
               for rig, name, start in zip(rigs, names, (3, 38))]
    scene_fps = motion.load(names[0])['fps']
    assert scene.render.fps == scene_fps and scene.render.fps_base == 1
    assert scene.frame_start == 3
    assert scene.frame_end == max(math.ceil(a.frame_range[1]) for a in actions)
    for rig, action, name in zip(rigs, actions, names):
        clip = motion.load(name)
        data = clip['types']['male']
        start, end = action.frame_range
        duration = (end - start) / scene_fps
        assert math.isclose(duration, (len(data['frames']) - 1) / clip['fps'], abs_tol=1e-6)
        bag = action.layers[0].strips[0].channelbag(rig.animation_data.action_slot)
        forward = bag.fcurves.find('location', index=1)
        distance = forward.evaluate(start) - forward.evaluate(end)
        assert math.isclose(distance / duration, data['speed'], abs_tol=1e-5)
    print(f'MIXED {names} at {scene_fps} fps')

bpy.ops.wm.read_factory_settings(use_empty=True)
rig = make_rig()
motion.apply(rig, 'walk1', body='male')
action = motion.apply(rig, converted, body='male')
assert bpy.context.scene.render.fps == 24
assert tuple(action.frame_range) == (1, samples[1][2])
"""
    env = dict(os.environ, MOTION_JSON=str(output),
               MOTION_SAMPLES=json.dumps([(str(src), name, frames) for src, name, frames in SAMPLES]))
    log = run_blender("--python-expr", smoke, env=env)
    assert log.count("LOADED ") == 6
    assert log.count("MIXED ") == 2


@pytest.mark.skipif(not BLENDER.exists(), reason="requires Blender")
def test_replacing_all_active_motions_shortens_scene_range():
    run_blender("--python-expr", """
import bpy
import sys

sys.path.insert(0, 'blender')
from meebits_kit import motion

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
rigs = []
for name in ('First', 'Second'):
    armature = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, armature)
    scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    armature.edit_bones.new('pelvis').tail.z = 1
    bpy.ops.object.mode_set(mode='OBJECT')
    rigs.append(rig)

for rig in rigs:
    long = motion.apply(rig, 'idle1', move=False, body='male')
long_end = long.frame_range[1]
assert scene.frame_end == long_end

short = motion.apply(rigs[0], 'walk1', move=False, body='male')
assert short.frame_range[1] < long_end
assert scene.frame_end == long_end

motion.apply(rigs[1], 'walk1', move=False, body='male')
assert scene.frame_end == short.frame_range[1]
""")


@pytest.mark.skipif(not BLENDER.exists(), reason="requires Blender")
def test_unreal_export_preserves_mixed_clip_durations(tmp_path):
    clip = make_clip(name="native24")
    for variant in clip["types"].values():
        del variant["frames"][7:]
    (tmp_path / "native24.json").write_text(json.dumps(clip))
    shutil.copyfile(MOTIONS / "walk1.json", tmp_path / "walk1.json")
    out = tmp_path / "mixed.glb"
    setup = """
import bpy
import os
import runpy
import sys

sys.path.insert(0, 'blender')
from meebits_kit import core, motion

def local_rig(*args):
    armature = bpy.data.armatures.new('Skeleton')
    rig = bpy.data.objects.new('Meebit', armature)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for name, head in (
        ('pelvis', (0, 0, .5)), ('upperarm_l', (.25, 0, 1)), ('upperarm_r', (-.25, 0, 1)),
        ('lowerarm_l', (.44, 0, 1)), ('lowerarm_r', (-.44, 0, 1)), ('hand_l', (.62, 0, 1)),
    ):
        bone = armature.edit_bones.new(name)
        bone.head = head
        bone.tail = (head[0], head[1], head[2] + .1)
        if name != 'pelvis':
            bone.parent = armature.edit_bones['pelvis']
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add()
    mesh = bpy.context.object
    mesh.parent = rig
    mesh.vertex_groups.new(name='pelvis').add(list(range(len(mesh.data.vertices))), 1, 'REPLACE')
    mesh.modifiers.new('Armature', 'ARMATURE').object = rig
    return rig

core.load = local_rig
motion.DIR = os.environ['MOTION_JSON']
sys.argv = ['blender', '--', '17600', os.environ['MOTION_GLB'], 'walk1,native24']
runpy.run_path('unreal/meebit_to_unreal.py')
"""
    run_blender("--python-expr", setup, env=dict(os.environ, MOTION_JSON=str(tmp_path), MOTION_GLB=str(out)))
    raw = out.read_bytes()
    size, = struct.unpack_from("<I", raw, 12)
    gltf = json.loads(raw[20:20 + size])
    durations = {}
    for animation in gltf["animations"]:
        timestamps = [gltf["accessors"][s["input"]] for s in animation["samplers"]]
        durations[animation["name"]] = max(t["max"][0] for t in timestamps) - min(t["min"][0] for t in timestamps)
    walk = json.loads((tmp_path / "walk1.json").read_text())
    assert durations["walk1"] == pytest.approx((len(walk["types"]["male"]["frames"]) - 1) / 30)
    assert durations["native24"] == pytest.approx((len(clip["types"]["male"]["frames"]) - 1) / 24)


@pytest.mark.skipif(not BLENDER.exists(), reason="requires Blender")
@pytest.mark.parametrize("use_sample,extra,error", [
    (False, [], "No FBX inputs found"),
    (True, ["--name", "idle1"], "refusing to overwrite official motion 'idle1'"),
])
def test_converter_rejects_bad_input(tmp_path, use_sample, extra, error):
    source = SAMPLES[0][0] if use_sample else tmp_path
    if not source.exists():
        pytest.skip("requires the first staged Cascadeur FBX")
    result = subprocess.run(
        [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "--python",
         "scripts/import_cascadeur_fbx.py", "--", "--input", str(source),
         "--output-dir", str(tmp_path), *extra],
        cwd=ROOT, capture_output=True, text=True, check=False, timeout=60,
    )
    assert result.returncode != 0
    assert error in result.stderr
    assert not list(tmp_path.iterdir())
