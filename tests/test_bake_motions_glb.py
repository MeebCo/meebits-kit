"""Unit and headless Blender smoke tests for scripts/bake_motions_glb.py."""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SCRIPTS_DIR = os.path.join(REPO_ROOT, "scripts")
MOTIONS_DIR = os.path.join(REPO_ROOT, "blender", "meebits_kit", "motions")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import bake_motions_glb as bmg


def _clean_metrics(n: int = 10):
    """Build synthetic per-frame metrics representing a healthy Meebit animation."""
    return {
        "leg_twist_x_series": {b: [0.0] * n for b in bmg.LEG_TWIST_BONES},
        "calf_y_series": {
            "calf_l": [-5.0, -20.0, -45.0, -30.0, -10.0] * (n // 5),
            "calf_r": [-30.0, -10.0, -5.0, -20.0, -45.0] * (n // 5),
        },
        "arm_drop_z_series": {
            "l": [-0.18] * n,
            "r": [-0.18] * n,
        },
        "upperarm_local_z_series": {
            "l": [-1.22] * n,
            "r": [-1.22] * n,
        },
        "min_foot_z_per_frame": [0.002] * n,
    }


class TestBaileyMotionLibrary(unittest.TestCase):
    def test_all_23_motions_have_all_three_variants(self):
        expected = {
            "idle1", "idle2", "idle3", "idle4", "idle5",
            "walk1", "walk2", "walk3", "walk4", "walk5",
            "run1", "run2", "run3",
            "chat1", "chat2", "chat3",
            "greet1", "greet2", "greet3", "greet4",
            "present1", "present2", "present3",
        }
        found = {f[:-5] for f in os.listdir(MOTIONS_DIR) if f.endswith(".json")}
        missing = expected - found
        self.assertFalse(missing, f"Missing official motions: {sorted(missing)}")
        for name in sorted(found):
            with open(os.path.join(MOTIONS_DIR, f"{name}.json")) as f:
                data = json.load(f)
            for variant in bmg.VARIANTS:
                self.assertIn(variant, data["types"], f"{name} missing variant {variant}")
                self.assertGreater(len(data["types"][variant]["frames"]), 0)


class TestRigQAUnit(unittest.TestCase):
    def test_quat_twist_x_deg(self):
        self.assertAlmostEqual(bmg.quat_twist_x_deg(1.0, 0.0), 0.0, places=5)
        self.assertAlmostEqual(
            bmg.quat_twist_x_deg(math.cos(math.radians(22.5)), math.sin(math.radians(22.5))),
            45.0,
            places=4,
        )
        self.assertAlmostEqual(
            bmg.quat_twist_x_deg(math.cos(math.radians(-45.0)), math.sin(math.radians(-45.0))),
            -90.0,
            places=4,
        )

    def test_healthy_clip_passes(self):
        qa = bmg.evaluate_rig_qa_metrics("walk1", "walk", **_clean_metrics())
        self.assertTrue(qa["passed"], qa["failures"])
        self.assertEqual(qa["failures"], [])

    def test_detects_foot_twist_wiggle_on_local_x(self):
        m = _clean_metrics()
        # High-frequency alternating foot-twist wiggle on foot_l local X
        m["leg_twist_x_series"]["foot_l"] = [0.0, 35.0, -35.0, 35.0, -35.0] * 2
        qa = bmg.evaluate_rig_qa_metrics("walk1", "walk", **m)
        self.assertFalse(qa["passed"])
        self.assertTrue(any("foot_l" in msg and "local-X" in msg for msg in qa["failures"]))

    def test_detects_forward_knee_bend_on_local_y(self):
        m = _clean_metrics()
        m["calf_y_series"]["calf_r"] = [-5.0, 0.0, 28.0, 12.0, 0.0] * 2
        qa = bmg.evaluate_rig_qa_metrics("walk1", "walk", **m)
        self.assertFalse(qa["passed"])
        self.assertTrue(any("calf_r" in msg and "hyperextension" in msg for msg in qa["failures"]))

    def test_detects_mirror_arm_up_bug(self):
        m = _clean_metrics()
        # Right arm raised above T-pose due to mirrored +Z sign bug
        m["arm_drop_z_series"]["r"] = [0.16] * 10
        m["upperarm_local_z_series"]["r"] = [1.22] * 10
        qa = bmg.evaluate_rig_qa_metrics("idle1", "idle", **m)
        self.assertFalse(qa["passed"])
        self.assertTrue(any("arm_r" in msg or "upperarm_r" in msg for msg in qa["failures"]))

    def test_detects_floating_and_buried_ground_contact(self):
        m_float = _clean_metrics()
        m_float["min_foot_z_per_frame"] = [0.22] * 10
        qa_float = bmg.evaluate_rig_qa_metrics("idle1", "idle", **m_float)
        self.assertFalse(qa_float["passed"])
        self.assertTrue(any("ground contact" in msg for msg in qa_float["failures"]))

        m_buried = _clean_metrics()
        m_buried["min_foot_z_per_frame"] = [-0.15] * 10
        qa_buried = bmg.evaluate_rig_qa_metrics("idle1", "idle", **m_buried)
        self.assertFalse(qa_buried["passed"])
        self.assertTrue(any("ground contact" in msg for msg in qa_buried["failures"]))

    def test_build_manifest_summary(self):
        clips = [
            {"variant": "male", "motion": "idle1", "qa_passed": True},
            {"variant": "female", "motion": "idle1", "qa_passed": True},
        ]
        manifest = bmg.build_manifest(
            clips=clips,
            blender_version="5.2.2 LTS",
            variants=["male", "female"],
            variant_tokens=bmg.DEFAULT_VARIANT_TOKENS,
        )
        self.assertEqual(manifest["clip_count"], 2)
        self.assertEqual(manifest["motion_count"], 1)
        self.assertTrue(manifest["qa_summary"]["all_passed"])


@unittest.skipUnless(shutil.which("blender"), "Blender CLI not found on PATH")
class TestBakeMotionsBlenderSmoke(unittest.TestCase):
    def test_cli_smoke_bake_and_reimport_qa(self):
        with tempfile.TemporaryDirectory(prefix="test_bake_glb_") as tmpdir:
            cmd = [
                "blender", "-b", "--factory-startup", "--online-mode", "--python-exit-code", "1",
                "--python", os.path.join(SCRIPTS_DIR, "bake_motions_glb.py"),
                "--",
                "--output-dir", tmpdir,
                "--variants", "male,female,visitor",
                "--motions", "idle1,walk1",
                "--verify-reimport",
            ]
            res = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=180)
            self.assertEqual(res.returncode, 0, f"Blender CLI failed:\n{res.stdout}\n{res.stderr}")

            manifest_path = os.path.join(tmpdir, "manifest.json")
            self.assertTrue(os.path.isfile(manifest_path))
            with open(manifest_path) as f:
                manifest = json.load(f)

            self.assertEqual(manifest["clip_count"], 6)
            self.assertEqual(manifest["motion_count"], 2)
            self.assertTrue(manifest["qa_summary"]["all_passed"])

            expected_bones = {"male": 87, "female": 95, "visitor": 87}
            for entry in manifest["clips"]:
                for key in ("duration", "fps", "frame_count", "bone_count", "loop", "file_size"):
                    self.assertIn(key, entry)
                self.assertEqual(entry["fps"], 30)
                self.assertEqual(entry["bone_count"], expected_bones[entry["variant"]])
                self.assertGreater(entry["duration"], 0.0)
                self.assertGreater(entry["file_size"], 0)
                self.assertTrue(entry["qa_passed"])

                glb_path = os.path.join(tmpdir, entry["file"])
                self.assertTrue(os.path.isfile(glb_path))
                hdr = bmg.inspect_glb_header(glb_path)
                self.assertEqual(hdr["animation_count"], 1)
                self.assertEqual(hdr["animation_names"], [entry["motion"]])
                self.assertEqual(hdr["mesh_count"], 0)
                self.assertAlmostEqual(hdr["start_time_s"], 0.0, places=4)
                self.assertAlmostEqual(hdr["duration_s"], entry["duration"], places=3)


if __name__ == "__main__":
    unittest.main()
