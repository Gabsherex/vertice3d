import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from vertice import api
from vertice.contract import Issue, decode, validate
from vertice.model import Scene

ROOT = Path(__file__).resolve().parents[1]


def scene(**props):
    return {"objects": {"box": {"type": "box", **props}}}


class ContractTests(unittest.TestCase):
    def assert_issue(self, code, data):
        with self.assertRaises(Issue) as caught:
            validate(data)
        self.assertEqual(caught.exception.payload["error"], code)
        return caught.exception.payload

    def test_examples_and_schema(self):
        self.assertEqual(Scene.model_json_schema()["additionalProperties"], False)
        for name in ("atlas", "flange"):
            data = api.read(ROOT / "examples" / f"{name}.json")
            self.assertGreater(api.check(data)["tri_estimate"], 0)

    def test_untrusted_fields_and_duplicate_keys(self):
        self.assertEqual(self.assert_issue("schema", scene(script="x"))["path"], "/objects/box/script")
        self.assert_issue("schema", scene(p=[0, 0, float("inf")]))
        self.assert_issue("schema", scene(s=0))
        self.assert_issue("schema", scene(segments=3))
        self.assert_issue("schema", {"objects": {"../file": {"type": "box"}}})
        for text in ('{"a":1,"a":2}', '{"a":NaN}', 'oops'):
            with self.assertRaises(Issue):
                decode(text)

    def test_references_and_cycles(self):
        self.assert_issue("cycle", scene(parent="box"))
        self.assert_issue("reference", scene(parent="missing"))
        self.assert_issue("reference", scene(mat="gold"))
        self.assert_issue("boolean", scene(mods=[{"op": "subtract", "with_id": "box"}]))
        data = scene(parent="pivot")
        data["objects"]["pivot"] = {"type": "group"}
        model, _ = validate(data)
        self.assertEqual(list(model["objects"]), ["pivot", "box"])
        data["objects"]["pivot"]["parent"] = "box"
        self.assert_issue("cycle", data)

    def test_geometry(self):
        mesh = dict(type="mesh", vertices=[[0, 0, 0], [1, 0, 0], [1, 1, 1]])
        for face in [[0, 1, 3], [1, 1, 0], [-1, 0, 1]]:
            self.assert_issue("face", scene(**mesh, faces=[face]))
        self.assert_issue("profile", scene(type="lathe", profile=[[0, 0], [-1, 2]]))
        self.assert_issue("polygon", scene(type="extrude", points=[[0, 0], [1, 0], [2, 0]], height=1))
        self.assert_issue("texture", scene(type="sphere", texture=512))
        self.assert_issue("limit", scene(mods=[{"op": "subdiv", "levels": 4}] * 4))
        self.assert_issue("limit", scene(type="torus", segments=256, sides=256, repeat={"arc": 360, "n": 30}))

    def test_animation(self):
        for frame in (1, 1.5, 50):
            self.assert_issue("frame", scene(keys={"p": [[1, 0, 0, 0], [frame, 1, 1, 1]]}))
        validate(scene(keys={"p": [[1, 0, 0, 0], [49, 1, 1, 1]]}))
        self.assert_issue("animation", scene(spin=[0, 0, 10], keys={"r": [[1, 0, 0, 0], [2, 0, 0, 1]]}))
        self.assert_issue("scale", scene(keys={"s": [[1, 1, 1, 1], [2, 0, 1, 1]]}))

    def test_easing_and_style(self):
        for ease in ("back", "out-back", "in-back", "smooth", [0.68, -0.55, 0.27, 1.55]):
            validate(scene(ease=ease, keys={"p": [[1, 0, 0, 0], [9, 0, 0, 1]]}))
        payload = self.assert_issue("schema", scene(ease=[1.2, 0, 0.5, 1]))
        self.assertEqual(payload["path"], "/objects/box")
        self.assert_issue("schema", scene(ease=[0.1, 0.2, 0.3]))
        self.assert_issue("schema", scene(ease="elastic"))
        validate({"style": "toon", "outline": 2, **scene()})
        self.assert_issue("schema", {"style": "anime", **scene()})
        self.assert_issue("schema", {"outline": -1, **scene()})

    def test_horn_displace_and_textures(self):
        validate({"lowpoly": True, "objects": {"h": {"type": "horn", "curve": -45,
                  "mods": [{"op": "displace", "strength": 0.1}]}}})
        self.assert_issue("schema", {"objects": {"h": {"type": "horn", "rings": 0}}})
        mats = {"m": {"pattern": "cracks"}}
        validate({"mats": mats, "objects": {"b": {"type": "box", "mat": "m", "texture": 256}}})
        self.assert_issue("texture", {"objects": {"b": {"type": "box", "texture": 256}}})
        self.assert_issue("schema", {"mats": {"m": {"jitter": 2}}, "objects": {"b": {"type": "box"}}})

    def test_rig_skin_and_bone_attachments(self):
        rig = {"type": "rig", "bones": {
            "base": {"head": [0, 0, 0], "tail": [0, 0, 1]},
            "top": {"head": [0, 0, 1], "tail": [0, 0, 2], "parent": "base"}},
            "actions": {"bend": {"frames": 24, "bones": {"top": {"r": [[1, 0, 0, 0], [25, 45, 0, 0]]}}}},
            "play": ["bend"]}
        def rigged(**changes):
            data = {"objects": {"rig": json.loads(json.dumps(rig)),
                                "bar": {"type": "cylinder", "skin": {"rig": "rig"}},
                                "cap": {"type": "sphere", "parent": "rig", "bone": "top"}}}
            for path, value in changes.items():
                target = data["objects"]
                *keys, last = path.split("/")
                for key in keys:
                    target = target[key]
                target[last] = value
            return data
        model, _ = validate(rigged())
        self.assertEqual(list(model["objects"])[0], "rig")
        self.assertEqual(validate(rigged())[1]["tri_estimate"], validate(rigged(**{"rig/show": False}))[1]["tri_estimate"])
        self.assert_issue("reference", rigged(**{"rig/bones/top/parent": "missing"}))
        self.assert_issue("cycle", rigged(**{"rig/bones/base/parent": "top"}))
        self.assert_issue("bone", rigged(**{"rig/bones/top/tail": [0, 0, 1]}))
        self.assert_issue("reference", rigged(**{"rig/play": ["jump"]}))
        self.assert_issue("frame", rigged(**{"rig/actions/bend/bones/top/r": [[1, 0, 0, 0], [26, 1, 0, 0]]}))
        self.assert_issue("reference", rigged(**{"rig/actions/bend/bones": {"arm": {"r": [[1, 0, 0, 0], [2, 0, 0, 0]]}}}))
        self.assert_issue("reference", rigged(**{"cap/bone": "hand"}))
        self.assert_issue("bone", rigged(**{"cap/parent": "bar"}))
        self.assert_issue("skin", rigged(**{"bar/skin": {"rig": "cap"}}))
        self.assert_issue("reference", rigged(**{"bar/skin": {"rig": "rig", "bones": ["arm"]}}))
        self.assert_issue("skin", rigged(**{"bar/parent": "cap"}))
        self.assert_issue("repeat", rigged(**{"bar/repeat": {"n": 2, "step": [1, 0, 0]}}))
        self.assert_issue("schema", rigged(**{"bar/skin": {"rig": "rig", "weights": "magic"}}))
        self.assert_issue("schema", rigged(**{"rig/bones/a.b": {"head": [0, 0, 0], "tail": [1, 0, 0]}}))
        character = api.read(ROOT / "examples" / "tronquinho.json")
        self.assertEqual(len(api.check(character)["plan"]) > 0, True)
        self.assertEqual(len(character["objects"]["esqueleto"]["bones"]), 17)

    def test_preview_and_html_planning(self):
        plan = api.check(scene(), ["preview"], "draft")["plan"]
        self.assertEqual(plan["preview_mp_samples"], 4 * 256 * 256 * 4 / 1e6)
        self.assertEqual(plan["mp_samples"], plan["preview_mp_samples"])
        final = api.check(scene(), ["preview"], "final")["plan"]
        self.assertEqual(final["preview_mp_samples"], 4 * 256 * 256 * 8 / 1e6)
        atlas = api.read(ROOT / "examples" / "atlas.json")
        self.assertEqual(api.check(atlas, ["html"], budget=1)["plan"]["bake_pixels"], 512**2 + 256**2)

    def test_runtime_selection(self):
        with patch.dict("os.environ", {"BLENDER": "/nao/existe/blender"}):
            with self.assertRaises(Issue):
                api.runtime()
        with patch.dict("os.environ", {"VERTICE_PYTHON": "python3"}, clear=False), \
                patch("shutil.which", side_effect=lambda name: None if name == "blender" else "/usr/bin/" + name):
            import os
            os.environ.pop("BLENDER", None)
            self.assertEqual(api.runtime()[0], "bpy")

    def test_planning_without_blender(self):
        with patch("vertice.api.engine_id", side_effect=AssertionError):
            result = api.check(scene(), ["png", "mp4"], "draft", budget=1)
        self.assertEqual(result["plan"]["render_frames"], 49)
        self.assertEqual(result["plan"]["mp_samples"], 480 * 360 * 4 * 49 / 1e6)
        self.assertFalse(result["plan"]["within_budget"])
        self.assertEqual(api.check(scene(), ["glb", "stats"], budget=0)["plan"]["mp_samples"], 0)
        atlas = api.read(ROOT / "examples" / "atlas.json")
        self.assertEqual(api.check(atlas, ["glb"])["plan"]["bake_pixels"], 512**2 + 256**2)
        for budget, profile in [(1, "draft"), (70, "standard"), (150, "final")]:
            self.assertEqual(api.check(atlas, ["png"], "auto", budget=budget)["plan"]["profile"], profile)

    def test_reject_expensive_work_before_starting_process(self):
        with tempfile.TemporaryDirectory() as tmp, patch("vertice.api.engine_id", return_value=("test", 1)), \
                patch("vertice.api.worker", side_effect=AssertionError):
            with self.assertRaises(Issue) as err:
                api.build(scene(), tmp, ["png"], budget=0)
            self.assertEqual(err.exception.payload["error"], "budget")

    def test_patch_validation_is_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "project.json"
            revision = api.edit(path, scene(mat="#ffffff"), rev="new")["rev"]
            saved = path.read_bytes()
            with self.assertRaises(Issue):
                api.edit(path, {"objects": {"box": {"mat": "missing"}}})
            self.assertEqual(saved, path.read_bytes())
            delta = {"objects": {"box": {"mat": None, "p": [1, 2, 3]}}}
            self.assertTrue(api.edit(path, delta, rev=revision)["changed"])
            self.assertFalse(api.edit(path, delta)["changed"])
            self.assertEqual(api.inspect_scene(api.read(path), "/objects/box/p/2")["value"], 3)
            self.assertNotIn("mat", api.read(path)["objects"]["box"])
            with self.assertRaises(Issue):
                api.edit(path, delta, rev=revision)

    def test_competing_writers(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "race.json"
            rev = api.edit(file, scene())["rev"]

            def write(n):
                try:
                    return api.edit(file, {"frames": n}, rev)["ok"]
                except Issue as error:
                    return error.payload["error"]
            with ThreadPoolExecutor(2) as pool:
                self.assertCountEqual(pool.map(write, (3, 4)), [True, "conflict"])
            self.assertIn(json.loads(file.read_text())["frames"], (3, 4))
