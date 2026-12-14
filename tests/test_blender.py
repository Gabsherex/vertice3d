"""End-to-end checks use real Blender processes with a tiny render budget."""

import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vertice import api
from vertice.contract import Issue
from vertice.templates import template

ROOT = Path(__file__).resolve().parents[1]
try:
    BLENDER = api.runtime()
except Issue:
    BLENDER = None


def gltf(path):
    data = Path(path).read_bytes()
    magic, version, length, chunk, kind = struct.unpack_from("<4sIII4s", data)
    if (magic, version, length, kind) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError("invalid GLB")
    return json.loads(data[20:20 + chunk])


def float_vectors(path, doc, index, components=3):
    """Read a packed float vector accessor from the GLB binary chunk."""
    data = Path(path).read_bytes()
    json_length = struct.unpack_from("<I", data, 12)[0]
    binary = data[20 + json_length + 8:]
    accessor = doc["accessors"][index]
    view = doc["bufferViews"][accessor["bufferView"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    floats = struct.unpack_from(f"<{components * accessor['count']}f", binary, start)
    return [floats[i:i + components] for i in range(0, len(floats), components)]


@unittest.skipUnless(BLENDER, "Blender unavailable")
class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = self.tmp.name

    def test_skinned_animation_and_normalized_weights(self):
        raw = api.read(ROOT / "examples" / "armature.json")
        raw["objects"]["ribbon"]["skin"]["weights"][2] = {"base": 1, "tip": 1}
        result = api.build(raw, self.out, ["stats", "blend", "glb", "html"], frame=25)
        stats, files = result["stats"], result["files"]
        self.assertEqual((stats["armatures"], stats["bones"], stats["skinned_meshes"]), (1, 2, 2))
        self.assertAlmostEqual(stats["bounds"][1][0], math.sin(math.pi / 3) + .18, places=5)
        self.assertIn('"rigs":', Path(files["html"]).read_text())
        doc = gltf(files["glb"])
        nodes = doc["nodes"]
        skin = doc["skins"][0]
        self.assertEqual({nodes[i]["name"] for i in skin["joints"]}, {"base", "tip"})
        self.assertIn("inverseBindMatrices", skin)
        ribbon = next(node for node in nodes if node["name"] == "ribbon")
        self.assertEqual(ribbon["skin"], 0)
        attrs = doc["meshes"][ribbon["mesh"]]["primitives"][0]["attributes"]
        self.assertIn("JOINTS_0", attrs)
        weights = float_vectors(files["glb"], doc, attrs["WEIGHTS_0"], 4)
        self.assertEqual(weights.count((.5, .5, 0, 0)), 2)
        self.assertTrue(all(abs(sum(row)-1) < 1e-6 for row in weights))
        channels = [c["target"] for c in doc["animations"][0]["channels"]]
        self.assertIn(("tip", "rotation"), [(nodes[c["node"]]["name"], c["path"]) for c in channels])

    def test_static_pose_and_proximity(self):
        raw = api.read(ROOT / "examples" / "armature.json")
        objs = raw["objects"]
        objs["rig"]["pose"] = {"tip": {"r": [0, 0, -60]}}
        # The ball is translated away from the origin in rest space.
        objs["ball"]["skin"] = {"rig": "rig", "auto": ["base", "tip"]}
        objs["ball"]["radius"] = .01
        result = api.build(raw, self.out, ["stats", "glb"], target="ball")
        self.assertAlmostEqual(result["stats"]["bounds"][1][0], .876, delta=.002)
        doc = gltf(result["files"]["glb"])
        tip = next(n for n in doc["nodes"] if n["name"] == "tip")
        self.assertAlmostEqual(abs(tip["rotation"][2]), .5)
        self.assertNotIn("animations", doc)

    def test_mirror_before_skin_and_independent_instances(self):
        raw = {"objects": {
            "rig": {"type": "armature", "preset": "face", "pose": {"head": {"p": [1, 0, 0]}}},
            "lock": {"type": "mesh", "vertices": [[1, 0, 0], [2, 0, 0], [1, 0, 1]], "faces": [[0, 1, 2]],
                     "mods": [{"op": "mirror"}], "skin": {"rig": "rig", "bone": "head"}},
            "copy": {"type": "instance", "of": "lock", "p": [0, 3, 0]},
        }}
        stats = api.build(raw, self.out)["stats"]
        self.assertEqual(stats["skinned_meshes"], 1)
        self.assertEqual(stats["bounds"], [[-2, 0, 0], [3, 3, 1]])
        lock = api.build(raw, self.out, target="lock")["stats"]
        self.assertEqual(lock["bounds"], [[-1, 0, 0], [3, 0, 1]])

    def test_both_wing_tips_rise(self):
        bird = template("bird")
        for side in ("L", "R"):
            bounds = api.build(bird, self.out, target="part_wing_tip_" + side, frame=13)["stats"]["bounds"]
            self.assertGreater(bounds[0][2], .8)

    def test_face_keeps_per_bone_easing_on_shared_action(self):
        lift = {"p": [[1, 0, 0, 0], [9, 0, .02, 0]]}
        rig = {"type": "armature", "preset": "face", "pose": {
            "brow_L": {"keys": lift, "ease": "step"},
            "brow_R": {"keys": lift, "ease": [.25, .25, .75, .75]}},
            "keys": {"p": [[1, 0, 0, 0], [9, 2, 0, 0]]}}
        raw = {"objects": {"rig": rig}}
        for side in ("L", "R"):
            raw["objects"][side] = {"type": "box", "s": .01,
                                    "skin": {"rig": "rig", "bone": "brow_" + side}}
        lo, hi = api.build(raw, self.out, frame=5)["stats"]["bounds"]
        self.assertAlmostEqual((hi[0] + lo[0]) / 2, 1)
        self.assertAlmostEqual(lo[2], -.005)
        self.assertAlmostEqual(hi[2], .015)

    def test_flange_topology_and_cache(self):
        raw = api.read(ROOT / "examples" / "flange.json")
        opts = dict(formats=["stats", "stl", "obj"], budget=0)
        first = api.build(raw, self.out, **opts)
        stat = first["stats"]
        self.assertEqual(stat["meshes"], 1)
        self.assertEqual(stat["nonmanifold_edges"], 0)
        self.assertEqual(stat["bounds"], [[-1.8, -1.2, -0.18], [1.8, 1.2, 0.18]])
        stl = Path(first["files"]["stl"])
        self.assertEqual(stl.stat().st_size, 84 + 50 * stat["triangles"])
        obj = Path(first["files"]["obj"])
        self.assertTrue(obj.with_suffix(".mtl").is_file())
        self.assertIn("mtllib scene.mtl", obj.read_text())
        with patch("vertice.api.worker", side_effect=AssertionError):
            hit = api.build(raw, self.out, quality="final", **opts)
            self.assertEqual(hit["cached"], opts["formats"])
        stl.write_bytes(b"corrupt")
        self.assertIsNone(api.cached(stl.parent, "stl"))

    def test_shapes_groups_instances_and_modifiers(self):
        scene = {"objects": {
            "root": {"type": "group", "p": [1, 2, 3]},
            "arm": {"type": "extrude", "points": [[0, 0], [1, 0], [0, 1]], "height": 1,
                    "parent": "root", "mods": [{"op": "mirror", "axis": "x"}]},
            "copy": {"type": "instance", "of": "arm", "mat": "#f03000", "p": [2, 0, 0],
                     "repeat": {"step": [0, 2, 0], "n": 2}},
            "tube": {"type": "tube", "points": [[0, 0, 0], [1, 1, 1], [0, 0, 2]]},
            "sheet": {"type": "mesh", "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
                      "faces": [[0, 1, 2]], "mods": [{"op": "shell", "thickness": 0.02},
                                                     {"op": "subdiv", "levels": 2}]},
            "cap": {"type": "cone", "top": 0.2}, "ball": {"type": "ico"},
            "loop": {"type": "torus", "radius": 1, "tube": 0.1},
        }}
        result = api.build(scene, self.out, ["stats", "glb"], target="root")
        self.assertEqual(result["stats"]["bounds"], [[0, 2, 2.5], [2, 3, 3.5]])
        self.assertEqual(result["stats"]["meshes"], 1)
        doc = gltf(result["files"]["glb"])
        self.assertEqual(len(doc["nodes"]), 9)
        self.assertNotIn("animations", doc)

    def test_assets_animation_and_materials(self):
        scene = {
            "frames": 6, "fps": 6, "render": {"size": [96, 64], "samples": 1},
            "mats": {"bands": {"pattern": "bands", "second": "#062547"}},
            "objects": {
                "body": {"type": "sphere", "segments": 16, "texture": 128, "mat": "bands",
                         "spin": [0, 0, 360], "keys": {"p": [[1, 0, 0, 0], [6, 1, 0, 0]]}},
                "base": {"type": "lathe", "profile": [[0, 0], [1, 0], [1, 0.1], [0, 0.1]]},
                "snow": {"type": "particles", "n": 3, "gravity": -2},
                "stage": {"type": "plane", "role": "stage"},
            },
            "camera": {"look": "body", "path": [[1, 4, -5, 3], [6, 5, -4, 4]], "fstop": 4},
            "fx": {"glow": 1, "mist": 0.01, "blur": 0.1},
        }
        formats = ["blend", "glb", "png", "mp4", "stats"]
        output = api.build(scene, self.out, formats, frame=6, target="body")
        files = {k: Path(v) for k, v in output["files"].items()}
        # At frame 6 the 16-sided equator is rotated by 300 degrees.
        # The nearest vertex to each axis is 7.5 degrees off-axis.
        radius = round(math.cos(math.radians(7.5)), 5)
        self.assertEqual(output["stats"]["bounds"], [[round(1-radius, 5), -radius, -1],
                                                      [round(1+radius, 5), radius, 1]])
        self.assertGreater(files["blend"].stat().st_size, 10000)
        self.assertEqual(struct.unpack_from(">II", files["png"].read_bytes(), 16), (96, 64))
        self.assertEqual(files["mp4"].read_bytes()[4:8], b"ftyp")
        if shutil.which("ffprobe"):
            count = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=nb_frames", "-of", "csv=p=0", str(files["mp4"])])
            self.assertEqual(int(count), 6)
        doc = gltf(files["glb"])
        self.assertEqual(len(doc["images"]), 1)
        self.assertNotIn("stage", [n["name"] for n in doc["nodes"]])
        self.assertEqual(len(doc["animations"]), 1)
        animation = doc["animations"][0]
        self.assertGreaterEqual(len(animation["channels"]), 5)
        times = doc["accessors"][animation["samplers"][0]["input"]]
        self.assertEqual((times["min"], times["max"]), ([0], [1]))
        with patch("vertice.api.worker", side_effect=AssertionError):
            reused = api.build(scene, self.out, ["png", "mp4", "glb"], frame=6, budget=0)
            self.assertEqual(reused["mp_samples"], 0)
            with self.assertRaises(Issue):
                api.build(scene, self.out, ["png"], frame=2, budget=0)

    def test_preview_toon_outline_html_and_overshoot(self):
        scene = {
            "frames": 24, "style": "toon", "outline": 2, "render": {"size": [64, 48], "samples": 1},
            "mats": {"steel": {"color": "#9aa3a8", "metal": 0.9, "rough": 0.2}},
            "objects": {
                "jump": {"type": "group", "ease": "back", "keys": {"p": [[1, 0, 0, 0], [25, 0, 0, 1]]}},
                "pawn": {"type": "lathe", "parent": "jump", "mat": "steel",
                         "profile": [[0, 0], [0.5, 0], [0.2, 0.6], [0.3, 1], [0, 1.1]]},
                "ball": {"type": "sphere", "parent": "jump", "radius": 0.3, "p": [0, 0, 1.3]},
            },
        }
        output = api.build(scene, self.out, ["stats", "preview", "png", "glb", "html"], frame=1)
        files = {k: Path(v) for k, v in output["files"].items()}
        self.assertEqual(struct.unpack_from(">II", files["preview"].read_bytes(), 16), (512, 512))
        self.assertEqual(struct.unpack_from(">II", files["png"].read_bytes(), 16), (64, 48))
        # The outline is a render effect: geometry and exports are unchanged.
        plain = api.build({**scene, "outline": 0, "style": "pbr"}, self.out, ["stats"])
        self.assertEqual(output["stats"]["triangles"], plain["stats"]["triangles"])
        doc = gltf(files["glb"])
        self.assertNotIn("outline", [m["name"] for m in doc["materials"]])
        # back easing goes below the start and above the end (anticipation and overshoot).
        animation = doc["animations"][0]
        channel = next(c for c in animation["channels"] if c["target"]["path"] == "translation")
        heights = float_vectors(files["glb"], doc, animation["samplers"][channel["sampler"]]["output"])
        # glTF is Y-up: Blender Z is the second component.
        self.assertLess(min(v[1] for v in heights), -0.01)
        self.assertGreater(max(v[1] for v in heights), 1.01)
        html = files["html"].read_text()
        self.assertIn('"toon": true', html)
        self.assertIn("OutlineEffect", html)
        glb = files["glb"].read_bytes()
        import base64
        self.assertIn(base64.b64encode(glb[:300]).decode()[:200], html)

    def test_horn_displace_lowpoly_and_baked_patterns(self):
        scene = {
            "lowpoly": True, "style": "toon", "render": {"size": [48, 48], "samples": 1},
            "mats": {"egg": {"color": "#f4ecd6", "pattern": "dots", "second": "#8fb879"},
                     "fur": {"color": "#ffffff", "jitter": 0.2}},
            "objects": {
                "horn": {"type": "horn", "radius": 0.1, "length": 1, "curve": 90, "segments": 8, "rings": 6},
                "egg": {"type": "lathe", "mat": "egg", "texture": 128, "segments": 12,
                        "profile": [[0, 0], [0.5, 0], [0.4, 0.5], [0, 0.7]]},
                "fur": {"type": "torus", "mat": "fur", "p": [2, 0, 0],
                        "mods": [{"op": "displace", "strength": 0.05, "scale": 0.1}]},
            },
        }
        output = api.build(scene, self.out, ["stats", "glb", "png"], target="horn")
        stats = output["stats"]
        self.assertEqual(stats["nonmanifold_edges"], 0)
        self.assertEqual(stats["triangles"], 8 * 6 * 2 - 8 + 8 - 2)
        # A 90 degree arc of length 1 ends at x = z = 2 / pi, where the tip is pointed.
        end = round(2 / math.pi, 2)
        self.assertAlmostEqual(stats["bounds"][1][2], end, delta=0.02)
        doc = gltf(output["files"]["glb"])
        self.assertEqual(len(doc["images"]), 1)
        colours = [p for m in doc["meshes"] for p in m["primitives"] if "COLOR_0" in p["attributes"]]
        self.assertEqual(len(colours), 3)

