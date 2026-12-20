"""MCP regression tests for saved edits, invalid patches and preview approval."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class MotionServerTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.server = subprocess.Popen(
            [sys.executable, "-B", str(Path(__file__).resolve().parents[1] / "codebase" / "motion.py"),
             "--workspace", str(self.root), "serve"],
            cwd=self.root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        )
        self.addCleanup(self.stop_server)
        self.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                    "clientInfo": {"name": "test", "version": "1"}})
        self.request("notifications/initialized")

    def stop_server(self):
        self.server.stdin.close()
        self.server.stdout.close()
        self.assertEqual(self.server.wait(timeout=10), 0)

    def request(self, method, params=None):
        message = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not method.startswith("notifications/"):
            message["id"] = 1
        print(json.dumps(message), file=self.server.stdin, flush=True)
        if "id" in message:
            return json.loads(self.server.stdout.readline())["result"]

    def call(self, name, expect_error=False, **arguments):
        result = self.request("tools/call", {"name": name, "arguments": arguments})
        self.assertEqual(result["isError"], expect_error, result["content"][0])
        return result["content"][0]["text"] if expect_error else result["structuredContent"]

    def test_edit_round_trip_and_invalid_patch(self):
        tools = self.request("tools/list")["tools"]
        self.assertEqual([tool["name"] for tool in tools], self.call("get_capabilities")["tools"])
        path = "reel.json"
        self.call("create_project", path=path)
        dot = {"id": "dot", "type": "ellipse", "width": 120, "height": 120, "fill": "#FFFFFF"}
        self.call("apply_scene", path=path, scene={"background": "#111111", "layers": [dot]})
        self.call("edit_scene", path=path, layer_id="dot", patch={"opacity": 0.5})
        saved = (self.root / path).read_bytes()
        for patch in ({"opacity": 2}, {"id": "new"}, {"width": None}):
            self.call("edit_scene", expect_error=True, path=path, layer_id="dot", patch=patch)
            self.assertEqual(saved, (self.root / path).read_bytes())
        self.assertEqual(self.call("inspect_scene", path=path, layer_id="dot")["opacity"], 0.5)
        self.assertTrue(self.call("validate_scene", path=path)["valid"])
        self.call("create_project", expect_error=True, path=path)
        self.call("create_project", expect_error=True, path="../outside.json")

    def test_edit_one_repeated_layer(self):
        path = "sequence.json"
        layer = {"type": "ellipse", "width": 20, "height": 20, "fill": "#111111",
                 "id": "dot", "repeat": {"count": 3, "offset": [30, 0]}}
        self.call("create_project", path=path, scene={"background": "#FFFFFF", "layers": [layer]})
        self.call("edit_scene", path=path, layer_id="dot-2", patch={"fill": "#FF0000"})
        self.assertEqual(self.call("inspect_scene", path=path, layer_id="dot-2")["fill"], "#FF0000")
        self.assertEqual(self.call("inspect_scene", path=path, layer_id="dot-1")["fill"], "#111111")
        self.assertEqual(self.call("inspect_scene", path=path)["scene"]["layers"], [layer])

    def test_unreviewed_export_preserves_output(self):
        self.call("create_project", path="project.json")
        output = self.root / "film.mp4"
        output.write_bytes(b"previous version")
        error = self.call("render_video", expect_error=True, path="project.json",
                          output=output.name, accepted_preview="stale")
        self.assertIn("preview_id", error)
        self.assertEqual(output.read_bytes(), b"previous version")
