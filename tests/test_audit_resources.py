import json
import tempfile
import unittest
from pathlib import Path

from tools.audit_resources import audit


class AuditResourcesTests(unittest.TestCase):
    def test_local_references_and_image_formats(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            assets = root / "assets" / "zitraksmode"
            for child in ("models/item", "models/block", "blockstates", "textures/item"):
                (assets / child).mkdir(parents=True)
            (assets / "models/item/test.json").write_text(json.dumps({
                "parent": "minecraft:item/generated",
                "textures": {"layer0": "zitraksmode:item/good", "layer1": "#alias"},
                "overrides": [{"model": "zitraksmode:item/missing"}],
            }))
            (assets / "blockstates/test.json").write_text(json.dumps({
                "variants": {"": [{"model": "zitraksmode:block/absent"}]},
            }))
            (assets / "textures/item/good.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (assets / "textures/item/wrong.png").write_bytes(b"\xff\xd8\xffabc")
            report = audit(root)
            self.assertEqual(report["json_files_checked"], 2)
            self.assertEqual(report["explicit_local_model_texture_references_checked"], 3)
            self.assertEqual(len(report["missing_resources"]), 2)
            self.assertEqual(report["png_extension_formats"], {"jpeg": 1, "png": 1})
            self.assertEqual(report["non_png_files_with_png_extension"][0]["format"], "jpeg")

    def test_invalid_json_and_empty_tree(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "broken.json").write_text("{")
            report = audit(root)
            self.assertEqual(report["json_files_checked"], 1)
            self.assertEqual(report["invalid_json"][0]["path"], "broken.json")
            self.assertEqual(report["missing_resources"], [])


if __name__ == "__main__":
    unittest.main()
