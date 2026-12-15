import tempfile
import unittest
from pathlib import Path

try:
    from PIL import Image, ImageDraw
    from vertice import reference
    reference.need()
except Exception:  # optional extra not installed
    reference = None

from vertice import api


@unittest.skipIf(reference is None, "instale '.[ref]'")
class ReferenceTests(unittest.TestCase):
    def test_sheet_to_mesh(self):
        img = Image.new("RGB", (420, 300), "white")
        draw = ImageDraw.Draw(img)
        draw.ellipse((40, 20, 160, 280), fill="#c08040")     # front
        draw.rectangle((10, 140, 190, 160), fill="#c08040")  # arms
        draw.ellipse((270, 20, 350, 280), fill="#3060a0")    # profile
        draw.line((0, 150, 420, 150), fill="#cccccc")        # guide line, must be ignored
        with tempfile.TemporaryDirectory() as tmp:
            sheet, scene = Path(tmp, "sheet.png"), Path(tmp, "char.json")
            img.save(sheet)
            args = reference.arguments(__import__("argparse").ArgumentParser().add_subparsers()).parse_args(
                [str(scene), "--sheet", str(sheet), "--rows", "48", "--colors", "2"])
            out = reference.run(args)
            self.assertTrue(out["ok"])
            self.assertGreater(out["ref"]["iou"]["front"], 0.85)
            self.assertGreater(out["ref"]["iou"]["side"], 0.85)
            data = api.read(scene)
            self.assertTrue(all(o["type"] == "mesh" for o in data["objects"].values()))
            self.assertGreater(api.check(data)["tri_estimate"], 0)


if __name__ == "__main__":
    unittest.main()
