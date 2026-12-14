"""Skeleton contracts and templates can be checked without Blender."""

import unittest

from vertice.contract import Issue, validate
from vertice.guide import guide
from vertice.rigs import preset_bones
from vertice.templates import template


class RigTests(unittest.TestCase):
    def test_presets_and_animated_characters(self):
        required = {
            "human": {"hips", "forearm_L", "thumb2_L", "middle3_R", "foot_R"},
            "quadruped": {"front_paw_R", "hind_paw_L", "front_paw_L", "hind_paw_R", "tail3"},
            "bird": {"wing_tip_L", "wing_tip_R", "toes_L", "tail2", "beak_lower"},
            "face": {"lip_lower", "mouth_corner_R", "tongue", "nose"},
        }
        self.assertEqual(set(guide("rigs")["presets"]), set(required))
        for preset, expected in required.items():
            with self.subTest(preset=preset):
                raw = guide("template-" + preset)
                self.assertEqual(raw, template(preset))
                scene, report = validate(raw)
                rig = scene["objects"]["rig"]
                self.assertTrue(rig["pose"])
                bones = rig["bones"]
                self.assertEqual(bones, guide("bones-" + preset))
                self.assertTrue(expected | {"jaw", "brow_L", "eye_R", "lid_upper_L", "cheek_R"} <= bones.keys())
                self.assertEqual(report["bones"], len(bones))
                self.assertEqual(report["expanded"], report["objects"] + len(bones))
                for name, bone in bones.items():
                    if "parent" in bone:
                        self.assertLess(list(bones).index(bone["parent"]), list(bones).index(name))
                for name, obj in scene["objects"].items():
                    if name != "rig":
                        self.assertEqual(obj["parent"], "rig")

    def test_add_or_replace_bones_and_disable_face(self):
        extra = {"head": [0, 0, 2], "tail": [0, 0, 3], "parent": "head"}
        raw = {"objects": {"rig": {"type": "armature", "preset": "human", "face": False,
                                   "bones": {"antenna": extra, "head": {**extra, "parent": "neck", "roll": 20}}},
                           "hat": {"type": "box", "skin": {"rig": "rig"}}}}
        scene, _ = validate(raw)
        options = scene["objects"]["hat"]["skin"]["auto"]
        self.assertIn("antenna", options)
        self.assertNotIn("jaw", options)
        self.assertNotIn("root", options)
        self.assertEqual(scene["objects"]["rig"]["bones"]["head"]["roll"], 20)
        self.assertEqual(preset_bones("human")["head"]["roll"], 0)

    def test_invalid_bones_and_tracks(self):
        bone = {"head": [0, 0, 0], "tail": [0, 0, 1]}
        chain = {f"b{i}": dict(bone, parent=f"b{i-1}") if i else bone for i in range(65)}
        for code, props in [
            ("bones", {}),
            ("bone", {"bones": {"a": dict(bone, tail=bone["head"])}}),
            ("reference", {"bones": {"a": dict(bone, parent="ghost")}}),
            ("cycle", {"bones": {"a": dict(bone, parent="b"), "b": dict(bone, parent="a")}}),
            ("limit", {"bones": chain}),
            ("reference", {"preset": "bird", "pose": {"teeth": {}}}),
            ("frame", {"preset": "face", "pose": {"head": {"keys": {"r": [[1, 0, 0, 0], [50, 0, 1, 0]]}}}}),
            ("scale", {"preset": "face", "pose": {"head": {"keys": {"s": [[1, 1, 1, 1], [2, 1, 0, 1]]}}}}),
        ]:
            with self.subTest(code=code), self.assertRaises(Issue) as caught:
                validate({"objects": {"rig": {"type": "armature", **props}}})
            self.assertEqual(caught.exception.payload["error"], code)
            self.assertTrue(caught.exception.payload["path"].startswith("/objects/rig/"))

    def test_invalid_skin(self):
        for skin in [
            {"rig": "missing"}, {"rig": "piece"}, {"bone": "ghost"}, {"bone": "root"},
            {"bone": "jaw", "auto": ["head"]}, {"auto": ["head", "head"]},
            {"weights": [{"jaw": 1}] * 4}, {"weights": [{"unknown": 1}] * 3},
            {"weights": [{"jaw": 0}] * 3}, {"weights": [{}] * 3},
        ]:
            with self.subTest(skin=skin), self.assertRaises(Issue):
                validate({"objects": {
                    "rig": {"type": "armature", "preset": "face"},
                    "piece": {"type": "mesh", "faces": [[0, 1, 2]],
                              "vertices": [[0, 0, 0], [0, 0, 1], [1, 0, 0]],
                              "skin": {"rig": "rig", **skin}},
                }})
