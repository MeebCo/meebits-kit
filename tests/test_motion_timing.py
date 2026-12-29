"""Blender timing and FCurve compatibility tests for meebits_kit.motion.

Run headless inside Blender:
    blender -b --factory-startup --python-exit-code 1 --python tests/test_motion_timing.py

Under ordinary Python pytest (without bpy), this module skips cleanly instead of crashing.
"""
import math
from pathlib import Path
import sys
import unittest

try:
    import bpy  # type: ignore
except ImportError:
    bpy = None

if bpy is None and __name__ != "__main__":
    try:
        import pytest
        pytest.importorskip("bpy", reason="Blender bpy module not available in standalone Python")
    except ImportError:
        pass

if bpy is not None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
    from meebits_kit import motion


def _make_rig():
    armature = bpy.data.armatures.new("Timing test armature")
    rig = bpy.data.objects.new("Timing test rig", armature)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    pelvis = armature.edit_bones.new("pelvis")
    pelvis.head, pelvis.tail = (0, 0, 0), (0, 0, 1)
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


if bpy is not None:
    class MotionTimingTests(unittest.TestCase):
        def setUp(self):
            self.rig = _make_rig()
            self.scene = bpy.context.scene
            self.scene.render.fps, self.scene.render.fps_base = 24, 1.001
            self.scene.frame_start, self.scene.frame_end = 1, 1080
            self.scene.frame_set(125, subframe=0.5)

        def tearDown(self):
            bpy.data.objects.remove(self.rig, do_unlink=True)

        def timing(self):
            return (
                self.scene.render.fps,
                self.scene.render.fps_base,
                self.scene.frame_start,
                self.scene.frame_end,
                self.scene.frame_current,
                self.scene.frame_subframe,
            )

        def test_preserves_edit_and_authored_travel_speed(self):
            timing = self.timing()
            clip = motion.load("walk1")
            data = clip["types"]["female"]
            expected_seconds = (len(data["frames"]) - 1) / clip["fps"]
            effective_fps = timing[0] / timing[1]
            start = 48
            action = motion.apply(self.rig, "walk1", body="female", start=start, set_scene_timing=False)
            self.assertEqual(self.timing(), timing)
            self.assertAlmostEqual(action.frame_range.x, start, places=4)
            self.assertAlmostEqual((action.frame_range.y - start) / effective_fps, expected_seconds, places=4)
            end = start + expected_seconds * effective_fps
            self.scene.frame_set(math.floor(end), subframe=end % 1)
            self.assertAlmostEqual(self.rig.location.y, -data["speed"] * expected_seconds, places=4)

        def test_preserves_existing_range_for_present1(self):
            timing = self.timing()
            start = 240
            action = motion.apply(self.rig, "present1", body="male", start=start, set_scene_timing=False)
            self.assertEqual(self.timing(), timing)
            clip = motion.load("present1")
            expected_seconds = (len(clip["types"]["male"]["frames"]) - 1) / clip["fps"]
            effective_fps = timing[0] / timing[1]
            self.assertAlmostEqual((action.frame_range.y - start) / effective_fps, expected_seconds, places=4)

        def test_default_still_sets_preview_timing(self):
            clip = motion.load("greet1")
            count = len(clip["types"]["female"]["frames"])
            motion.apply(self.rig, "greet1", body="female", start=10)
            self.assertEqual(self.timing(), (clip["fps"], 1.0, 10, 10 + count - 1, 10, 0.0))


if __name__ == "__main__":
    if bpy is None:
        print("Skipping Blender motion timing tests (bpy not installed).")
        raise SystemExit(0)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(MotionTimingTests)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit(1)
