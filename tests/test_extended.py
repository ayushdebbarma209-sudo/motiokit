"""Regression checks for rich scenes, asset boundaries and review receipts."""

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from media import fetch
from motion import revision
from scene import build_input, validate
from portable import frame_svg


class ExtendedSceneTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.layer = {"id": "label", "type": "text", "text": "A & <B>", "fill": "#000000"}
        self.scene = {"background": "#FFFFFF", "layers": [self.layer]}
        self.doc = {
            "project": {"name": "Test", "resolution": [640, 360], "fps": 30, "duration": 4},
            "scene": self.scene,
        }

    def job(self, *times):
        return build_input(self.doc, self.root, list(times))

    def test_group_time_and_repeater(self):
        self.layer.update(
            parent="title",
            repeat={"count": 2, "stagger": {"beat": 1}, "offset": [30, 0]},
            animation={"opacity": [{"time": 0, "value": 0}, {"time": {"beat": 1}, "value": 1}]},
        )
        self.scene["bpm"] = 120
        self.scene["layers"].insert(0, {"id": "title", "type": "group", "loop": 2, "delay": 0.25})
        original = deepcopy(self.doc)
        job = self.job(0.5, 1, 2.5)
        self.assertEqual(job["frames"][0], job["frames"][2])
        self.assertEqual(job["frames"][0][2][4], 0)
        self.assertEqual(job["frames"][1][2][:5], [30, 0, 1, 0, 0.5])
        self.assertEqual(self.doc, original)
        self.assertIn("A &amp; &lt;B&gt;", frame_svg(job, job["frames"], [None] * 3))

    def test_color_curve_and_path(self):
        self.layer.update(
            motionPath=[[0, 0], [100, 200], [200, 0]],
            animation={
                "progress": [
                    {"time": 0, "value": 0},
                    {"time": 2, "value": 1, "easing": {"bezier": [0.5, 0, 0.5, 1]}},
                ],
                "fill": [{"time": 0, "value": "#FF0000"}, {"time": 2, "value": "#0000FF"}],
                "scaleX": [
                    {"time": 0, "value": 0},
                    {"time": 2, "value": 1, "easing": {"spring": [4, 1]}},
                ],
            },
        )
        middle, last = self.job(1, 2)["frames"]
        self.assertAlmostEqual(middle[0][0], 100, places=4)
        self.assertAlmostEqual(middle[0][1], 100, places=4)
        self.assertEqual(middle[0][5]["fill"], "#800080")
        self.assertGreater(middle[0][5]["scaleX"], 1)
        self.assertEqual(last[0][5]["scaleX"], 1)

    def test_cycles_and_invalid_curves(self):
        self.layer["parent"] = "label"
        self.assertIn("parent", str(validate(self.doc, self.root)))
        del self.layer["parent"]
        self.layer["animation"] = {
            "opacity": [{"time": 0, "value": 1, "easing": {"bezier": [2, 0, 1, 1]}}]
        }
        self.assertIn("opacity[0].easing", str(validate(self.doc, self.root)))
        self.scene["components"] = {"card": [{"id": "x", "type": "instance", "component": "card"}]}
        self.scene["layers"] = [{"id": "a", "type": "instance", "component": "card"}]
        self.assertIn("recursive", str(validate(self.doc, self.root)))

    def test_media_revision_and_traversal(self):
        self.scene["audio"] = [{"source": "song.wav"}]
        song = self.root / "song.wav"
        song.write_bytes(b"one")
        first = revision(self.doc, self.root)
        song.write_bytes(b"two")
        self.assertNotEqual(first, revision(self.doc, self.root))
        self.scene["audio"][0]["source"] = "../song.wav"
        self.assertIn("scene.audio", str(validate(self.doc, self.root)))

    def test_import_rejects_private_dns_before_connecting(self):
        with (
            patch("socket.getaddrinfo", return_value=[(None, None, None, None, ("127.0.0.1", 443))]),
            patch("socket.create_connection") as connect,
        ):
            with self.assertRaises(ValueError):
                fetch("https://example.org/logo.svg", self.root / "logo.svg")
            connect.assert_not_called()
