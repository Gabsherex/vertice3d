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

ROOT = Path(__file__).resolve().parents[1]
BLENDER = shutil.which(os.environ.get("BLENDER", "blender"))


def gltf(path):
    data = Path(path).read_bytes()
    magic, version, length, chunk, kind = struct.unpack_from("<4sIII4s", data)
    if (magic, version, length, kind) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError("invalid GLB")
    return json.loads(data[20:20 + chunk])


@unittest.skipUnless(BLENDER, "Blender unavailable")
class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = self.tmp.name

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
