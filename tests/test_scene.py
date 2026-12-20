"""Scene validation, SVG references, palette resolution and keyframe interpolation."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from scene import build_input, validate


class SceneTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "project"
        self.root.mkdir()
        self.layer = {"id": "dot", "type": "ellipse", "width": 80, "height": 80, "fill": "$ink"}
        self.doc = {
            "project": {"name": "Test", "resolution": [1080, 1920], "duration": 2, "fps": 30},
            "design": {"name": "Paper", "palette": {"ink": "#101010"}},
            "scene": {"background": "#FFFFFF", "layers": [self.layer]},
        }

    def test_palette_and_default_pose(self):
        result = build_input(self.doc, self.root, [0])
        self.assertEqual(result["layers"][0]["fill"], "#101010")
        self.assertEqual(result["frames"], [[[540, 960, 1, 0, 1]]])
        self.assertEqual(self.layer["fill"], "$ink")
        self.doc["scene"]["layers"].clear()
        self.assertEqual(validate(self.doc, self.root), [])

    def test_invalid_fields_have_paths(self):
        self.doc["project"].update(duration=0.125, resolution=[1079, 1920])
        self.doc["scene"]["layers"].append(self.layer.copy())
        self.layer.update(fill="$unknown", opacity=True, width=float("nan"))
        self.layer["animation"] = {
            "scale": [{"time": 0, "value": 0}, {"time": 0, "value": 1, "easing": "spring"}],
            "position": [{"time": 2, "value": [1]}],
        }
        paths = {error.split(":")[0] for error in validate(self.doc, self.root)}
        self.assertTrue({"project.duration", "project.resolution", "scene.layers[1].id"} <= paths)
        for key in ("width", "fill", "opacity", "animation.scale[1].time", "animation.scale[1].easing",
                    "animation.position[0].time", "animation.position[0].value"):
            self.assertIn("scene.layers[0]." + key, paths)
        with self.assertRaises(ValueError):
            build_input(self.doc, self.root, [0])

    def test_random_access_easing_holds_and_clamping(self):
        self.layer["animation"] = {
            "position": [{"time": 0.5, "value": [0, 10]},
                         {"time": 1.5, "value": [80, 90], "easing": "ease_out_cubic"}],
            "rotation": [{"time": 0, "value": 0}, {"time": 2, "value": 180}],
            "opacity": [{"time": 0, "value": 0}, {"time": 2, "value": 1, "easing": "ease_out_back"}],
        }
        saved = deepcopy(self.doc)
        frames = build_input(self.doc, self.root, [1, 2, 0, 1])["frames"]
        self.assertEqual(frames[0], [[70, 80, 1, 90, 1]])
        self.assertEqual(frames[1], [[80, 90, 1, 180, 1]])
        self.assertEqual(frames[2], [[0, 10, 1, 0, 0]])
        self.assertEqual(frames[3], frames[0])
        self.assertEqual(self.doc, saved)
        with self.assertRaises(ValueError):
            build_input(self.doc, self.root, [2.1])

    def test_svg_geometry_and_references(self):
        self.doc["scene"]["layers"] = [{"id": "logo", "type": "svg", "source": "logo.svg"}]
        source = self.root / "logo.svg"
        source.write_text('<svg viewBox="0 0 50 75"><path fill="url(#ink)" /></svg>')
        layer = build_input(self.doc, self.root, [0])["layers"][0]
        self.assertEqual((layer["width"], layer["height"], layer["source"]), (50, 75, str(source.resolve())))
        for data in ("<svg>", "<svg><script/></svg>", '<svg><use href="../other.svg"/></svg>',
                     '<svg><path fill="url(https://example.com/paint.svg)"/></svg>'):
            with self.subTest(data=data):
                source.write_text(data)
                self.assertTrue(any("layers[0].source:" in e for e in validate(self.doc, self.root)))
        outside = self.root.parent / "outside.svg"
        outside.write_text('<svg viewBox="0 0 10 10"/>')
        source.unlink()
        source.symlink_to(outside)
        self.assertTrue(any("inside the project" in e for e in validate(self.doc, self.root)))
