#!/usr/bin/env python3
"""Motiokit project tools, CLI and MCP stdio server."""

import argparse
import base64
import contextlib
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

if os.name == "nt":
    import msvcrt
else:
    import fcntl

from scene import EASINGS, build_input, validate, _svg
from media import fetch, media_path, mix
from timeline import expand, merge
import xml.etree.ElementTree as ET
from distribution import (
    ENTRY,
    VERSION,
    bundled_file,
    config,
    enable_libraries,
    ffmpeg_path,
    portable_available,
    renderer_name,
    setup,
)

ROOT = Path.cwd().resolve()
CACHE = None
STRING = {"type": "string", "minLength": 1}
OBJECT = {"type": "object"}
SECONDS = {"type": "number", "minimum": 0}
PATH = dict(STRING, description="Project JSON path relative to the workspace.")
TARGET = dict(STRING, description="Output path relative to the workspace.")
OVERWRITE = {
    "type": "boolean",
    "default": False,
    "description": "Set true only when the user authorized replacing this output.",
}
SCENE = dict(OBJECT, description="Scene with background and ordered layers.")
DESIGN = dict(OBJECT, description="Design name and palette mapping tokens to #RRGGBB.")
TOOLS = {}


def tool(name, description, required=(), **properties):
    schema = {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": False,
    }
    TOOLS[name] = {"name": name, "description": description, "inputSchema": schema}


tool("get_capabilities", "Discover supported scene properties, easing names, and outputs.")
tool(
    "create_project",
    "Create a new editable project. Defaults to an empty portrait reel.",
    ["path"],
    path=PATH,
    project=OBJECT,
    design=DESIGN,
    scene=SCENE,
)
tool(
    "apply_scene",
    "Replace the scene and optionally the design of an existing project.",
    ["path", "scene"],
    path=PATH,
    scene=SCENE,
    design=DESIGN,
)
tool(
    "edit_scene",
    "Merge a patch into a layer by ID. Null removes a property, arrays replace.",
    ["path", "layer_id", "patch"],
    path=PATH,
    layer_id=STRING,
    patch=OBJECT,
)
tool(
    "inspect_scene",
    "Read the complete saved project or a single layer.",
    ["path"],
    path=PATH,
    layer_id=STRING,
)
tool(
    "validate_scene",
    "Validate a saved project or a proposed full document at this path.",
    ["path"],
    path=PATH,
    document=OBJECT,
)
tool(
    "preview_frame",
    "Render a PNG at time in seconds. Review it before accepting export.",
    ["path", "output", "time"],
    path=PATH,
    output=TARGET,
    time=SECONDS,
    overwrite=OVERWRITE,
)
tool(
    "preview_sheet",
    "Preview 1 to 24 moments in seconds, in row order, as a PNG.",
    ["path", "output"],
    path=PATH,
    output=TARGET,
    overwrite=OVERWRITE,
    times={"type": "array", "items": SECONDS, "minItems": 1, "maxItems": 24},
    columns={"type": "integer", "minimum": 1, "maximum": 6},
)
tool(
    "import_asset",
    "Save a direct public HTTPS SVG, PNG or JPEG in the workspace.",
    ["url", "output"],
    url=STRING,
    output=TARGET,
)
tool(
    "render_video",
    "Export the accepted revision to MP4 or WebM with optional deliveries.",
    deliveries={
        "type": "array",
        "minItems": 1,
        "maxItems": 6,
        "items": {
            "type": "object",
            "required": ["output", "resolution"],
            "properties": {
                "output": TARGET,
                "resolution": {"type": "array", "items": {"type": "integer"}},
                "fit": {"enum": ["contain", "cover"]},
            },
        },
    },
    required=["path", "output", "accepted_preview"],
    path=PATH,
    output=TARGET,
    overwrite=OVERWRITE,
    accepted_preview=dict(STRING, description="preview_id from an approved frame or sheet."),
)


def capabilities():
    backend = renderer_name()
    encoder = "FFmpeg" if ffmpeg_path(ROOT) else ("AVFoundation" if backend == "swift" else None)
    ready = backend == "swift" or portable_available()
    outputs = ["PNG"] if ready else []
    if ready and encoder:
        outputs.append("MP4")
        if encoder == "FFmpeg":
            outputs.append("WebM")
    return {
        "version": VERSION,
        "renderer": backend,
        "setup_required": not ready or encoder is None,
        "tools": list(TOOLS),
        "format": "JSON",
        "time": "seconds",
        "anchor": "center",
        "project": {"name": "Untitled", "resolution": [1080, 1920], "fps": 30, "duration": 10},
        "extended_renderer": {
            "name": "portable",
            "ready": portable_available(),
            "requires": "Python 3.10+ setup for text, paths, groups, media, effects and dynamic styles",
        },
        "effects": [
            "stroke",
            "strokeWidth",
            "gradient (color array)",
            "shadow",
            "blur",
            "mask (SVG path)",
        ],
        "structure": ["parent", "components", "instance", "repeat"],
        "timing": ["scene.bpm", "time: {beat: n}", "delay", "loop", "repeat.stagger"],
        "audio": "scene.audio: [{source,start,trim,duration,volume}]",
        "curves": ["{bezier:[x1,y1,x2,y2]}", "{spring:[decay,cycles]}"],
        "layers": {
            "text": ["text", "font", "fontSize", "weight", "align", "fill"],
            "path": ["d", "width", "height", "fill"],
            "image": ["source", "width", "height"],
            "video": ["source", "width", "height", "trim"],
            "group": [],
            "instance": ["component"],
            "rect": ["width", "height", "fill", "radius (optional)"],
            "ellipse": ["width", "height", "fill"],
            "svg": ["source (project-relative)", "width and height (optional with viewBox)"],
        },
        "colors": "#RRGGBB or $token from design.palette",
        "animation": {
            "position": "[x,y] in pixels from top left",
            "rotation": "clockwise degrees",
            "scaleX": "horizontal multiplier",
            "scaleY": "vertical multiplier",
            "fill": "hex color or palette token",
            "width": "pixels",
            "height": "pixels",
            "radius": "pixels",
            "fontSize": "pixels",
            "progress": "0–1 on motionPath",
            "scale": "uniform multiplier",
            "opacity": "0 to 1",
        },
        "keyframes": "Each animation track is an array of {time, value, easing?}. Easing applies on arrival.",
        "easing": sorted(EASINGS),
        "outputs": outputs,
        "workspace": str(ROOT),
        "video_backend": encoder,
    }


def check_args(name, args):
    if name not in TOOLS:
        raise ValueError("Unknown tool: " + str(name))
    if not isinstance(args, dict):
        raise ValueError("Arguments must be a JSON object")
    schema = TOOLS[name]["inputSchema"]
    for key in schema["required"]:
        if key not in args:
            raise ValueError("Missing argument: " + key)
    for key, value in args.items():
        spec = schema["properties"].get(key)
        if not spec:
            raise ValueError("Unexpected argument: " + key)
        kind = spec["type"]
        if kind == "boolean" and type(value) is not bool:
            raise ValueError(key + " must be true or false")
        if kind == "object" and not isinstance(value, dict):
            raise ValueError(key + " must be an object")
        if kind == "string" and (not isinstance(value, str) or not value.strip()):
            raise ValueError(key + " must be a nonempty string")
        if key == "deliveries":
            if not isinstance(value, list) or not 1 <= len(value) <= 6:
                raise ValueError("deliveries: expected 1–6 variants")
            continue
        if kind == "array" and (not isinstance(value, list) or not 1 <= len(value) <= 24):
            raise ValueError(key + " must contain 1 to 24 timestamps")
        if kind == "integer" and (type(value) is not int or not 1 <= value <= 6):
            raise ValueError(key + " must be an integer between 1 and 6")


def local_path(value, extension):
    requested = Path(value)
    if requested.is_absolute():
        if not requested.is_relative_to(ROOT):
            raise ValueError("Path outside the workspace")
        requested = requested.relative_to(ROOT)
    path = ROOT
    for part in requested.parts:
        if part.startswith(".") or (os.name == "nt" and ":" in part):
            raise ValueError("Use a visible project path without parent traversal")
        path = path / part
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("Choose a project path without symbolic links or redirects")
    if path.suffix.lower() != extension or (path.exists() and not path.is_file()):
        raise ValueError(f"Choose a regular {extension} file inside the workspace")
    return path


def private_cache(workspace):
    # Use the OS user cache when possible. A sandbox may only allow its temp directory.
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    identity = os.getuid() if os.name != "nt" else "user"
    for parent in (base, Path(tempfile.gettempdir())):
        if not parent.is_absolute() or parent.resolve().is_relative_to(workspace):
            continue
        folder = parent / f"motiokit-{identity}"
        try:
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            info = folder.lstat()
            if folder.is_symlink() or not folder.is_dir() or folder.resolve().is_relative_to(workspace):
                continue
            if os.name != "nt" and (info.st_uid != identity or info.st_mode & 0o077):
                continue
            key = hashlib.sha256(os.fsencode(workspace)).hexdigest()
            cache = folder / key
            if cache.is_symlink():
                continue
            cache.mkdir(mode=0o700, exist_ok=True)
            if not os.access(cache, os.W_OK):
                continue
            return cache
        except OSError:
            continue
    raise ValueError("A private application cache outside the workspace is required")


@contextlib.contextmanager
def locked():
    # Serialize read/modify/write across local clients, including preview and export.
    if CACHE.is_symlink():
        raise ValueError("The workspace cache must be a local directory")
    CACHE.mkdir(mode=0o700, exist_ok=True)
    with (CACHE / "motion.lock").open("a+b") as handle:
        if os.name == "nt":
            handle.seek(0)
            deadline = time.monotonic() + 1800
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.1)
        else:
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def publish(pending, path, replace):
    local_path(str(path), path.suffix.lower())
    if replace:
        os.replace(pending, path)
    else:
        # Publish atomically only when the filename is still free.
        try:
            os.link(pending, path)
        except FileExistsError:
            raise ValueError(f"{path.name} already exists. Choose a new filename.") from None


def save(path, doc, replace):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        pending = Path(temp) / "project.json"
        pending.write_text(
            json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        publish(pending, path, replace)


def find_layer(doc, layer_id):
    for layer in doc["scene"]["layers"]:
        if layer["id"] == layer_id:
            return layer
    for layer in expand(doc["scene"]):
        if layer["id"] == layer_id:
            return layer
    raise ValueError(f"No layer with id {layer_id!r}")


def run_command(command, timeout):
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise ValueError(
            result.stderr.strip()[-2000:] or f"Renderer exited with code {result.returncode}"
        )


def renderer(portable):
    if portable:
        if not portable_available():
            raise ValueError("This scene requires the portable renderer. Run setup with Python 3.10+.")
        return [sys.executable, "-B", str(ENTRY), "_rasterize", str(ROOT)]
    source = bundled_file("native/main.swift")
    executable = CACHE / ("motion-render-" + hashlib.sha256(source).hexdigest())
    if not executable.is_file() or executable.is_symlink():
        with tempfile.TemporaryDirectory(dir=CACHE) as temp:
            pending = Path(temp) / "motion-render"
            swift = Path(temp) / "main.swift"
            swift.write_bytes(source)
            run_command(
                [
                    "/usr/bin/swiftc",
                    "-O",
                    "-module-cache-path",
                    CACHE / "modules",
                    swift,
                    "-o",
                    pending,
                ],
                180,
            )
            os.replace(pending, executable)
    return [executable]


def encode_movie(producer_command, source, output, request, ffmpeg):
    # Stream frames instead of storing gigabytes of intermediate PNG files.
    size = f"{request['width']}x{request['height']}"
    webm = output.suffix == ".webm"
    video_input = (
        ["-f", "image2pipe", "-c:v", "png"]
        if request["portable"]
        else ["-f", "rawvideo", "-pixel_format", "bgra", "-video_size", size]
    )
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        *video_input,
        "-framerate",
        str(request["fps"]),
        "-i",
        "pipe:0",
        *mix(request["audio"], len(request["frames"]) / request["fps"], webm),
        *codec(webm),
        output,
    ]
    with (
        tempfile.TemporaryFile() as log,
        subprocess.Popen(
            [*producer_command, source, "-"], stdout=subprocess.PIPE, stderr=log
        ) as producer,
    ):
        try:
            encoder = subprocess.run(
                command, stdin=producer.stdout, stderr=subprocess.PIPE, text=True, timeout=1800
            )
            producer.stdout.close()
            if producer.wait(timeout=30):
                log.seek(0)
                detail = log.read().decode(errors="replace").strip()
                raise ValueError(detail or encoder.stderr[-2000:] or "Renderer stopped early")
            if encoder.returncode:
                raise ValueError("FFmpeg error: " + encoder.stderr[-2000:])
        finally:
            if producer.poll() is None:
                producer.kill()


def codec(webm):
    if webm:
        return [
            "-c:v",
            "libvpx-vp9",
            "-deadline",
            "realtime",
            "-cpu-used",
            "6",
            "-crf",
            "28",
            "-b:v",
            "0",
            "-pix_fmt",
            "yuv420p",
        ]
    return [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ]


def variants(args, master, ffmpeg, output):
    results = []
    for i, item in enumerate(args.get("deliveries", [])):
        if not ffmpeg or not isinstance(item, dict) or set(item) - {"output", "resolution", "fit"}:
            raise ValueError("deliveries require FFmpeg and output, resolution, optional fit")
        size = item.get("resolution")
        fit = item.get("fit", "contain")
        if (
            not isinstance(size, list)
            or len(size) != 2
            or not all(type(n) == int and 2 <= n <= 4096 and n % 2 == 0 for n in size)
            or fit not in ("contain", "cover")
        ):
            raise ValueError(
                f"deliveries[{i}]: use even [width,height] from 2 to 4096 and contain or cover"
            )
        dest = movie_path(item.get("output"))
        if dest.exists() or dest == output or any(dest == d for _, d in results):
            raise ValueError("Choose fresh and distinct delivery paths")
        w, h = size
        vf = (
            f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
            if fit == "contain"
            else f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={w}:{h}"
        )
        pending = master.parent / f"variant{i}{dest.suffix.lower()}"
        webm = pending.suffix == ".webm"
        run_command(
            [
                ffmpeg,
                "-nostdin",
                "-loglevel",
                "error",
                "-i",
                master,
                "-vf",
                vf + ",setsar=1",
                *codec(webm),
                "-c:a",
                "libopus" if webm else "aac",
                pending,
            ],
            1800,
        )
        results.append((pending, dest))
    return results


def movie_path(value):
    if not isinstance(value, str) or Path(value).suffix.lower() not in (".mp4", ".webm"):
        raise ValueError("Choose an MP4 or WebM output")
    return local_path(value, Path(value).suffix.lower())


def revision(doc, base):
    digest = hashlib.sha256(json.dumps(doc, sort_keys=True).encode())
    digest.update((VERSION + renderer_name() + "-extended-1").encode())
    sources = {l["source"] for l in expand(doc["scene"]) if "source" in l}
    sources.update(a["source"] for a in doc["scene"].get("audio", []))
    for source in sorted(sources):
        part = hashlib.sha256()
        with (base / source).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024**2), b""):
                part.update(chunk)
        digest.update(part.digest())
    return digest.hexdigest()


def render(name, args, doc, path):
    video = name == "render_video"
    output = movie_path(args["output"]) if video else local_path(args["output"], ".png")
    duration = doc["project"]["duration"]
    fps = doc["project"]["fps"]
    frames = round(duration * fps)
    token = revision(doc, path.parent)
    receipt = CACHE / ("preview-" + token)
    if video:
        if args["accepted_preview"] != token or not receipt.is_file():
            raise ValueError("Preview the current scene and assets, then pass its accepted preview_id")
        times = [index / fps for index in range(frames)]
    elif name == "preview_frame":
        times = [args["time"]]
    else:
        times = args.get("times", [round((frames - 1) * i / 5) / fps for i in range(6)])
    for t in times:
        if type(t) not in (float, int) or not 0 <= t <= duration:
            raise ValueError(f"Preview times must be numbers between 0 and {duration} seconds")

    overwrite = args.get("overwrite", False)
    if output.exists() and not overwrite:
        raise ValueError(
            "Output exists. Choose a fresh path or confirm replacement with overwrite=true."
        )
    request = build_input(doc, path.parent, times)
    if any(entry.get("source") == str(output) for entry in request["layers"] + request["audio"]):
        raise ValueError("Choose an output separate from the input assets")
    if name == "preview_sheet":
        columns = min(len(times), args.get("columns", 3))
        rows = math.ceil(len(times) / columns)
        aspect = request["width"] / request["height"]
        cell = min(360, int(6000 * aspect / rows))
        if cell < 1 or cell / aspect < 1:
            raise ValueError("Scene aspect ratio is too extreme for a preview sheet")
        request.update(columns=columns, cellWidth=cell)

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        source = Path(temp) / "request.json"
        pending = Path(temp) / ("render" + output.suffix.lower())
        request["portable"] = request["rich"] or renderer_name() == "portable"
        encoder = ffmpeg_path(ROOT)
        if not encoder and (
            any(l["type"] == "video" for l in request["layers"])
            or video
            and (
                request["audio"]
                or output.suffix.lower() == ".webm"
                or request["portable"]
                or args.get("deliveries")
            )
        ):
            raise ValueError("This project needs FFmpeg. Run setup.")
        source.write_text(json.dumps(request, allow_nan=False), encoding="utf-8")
        ffmpeg = encoder if video else None
        if ffmpeg:
            encode_movie(renderer(request["portable"]), source, pending, request, ffmpeg)
        else:
            run_command([*renderer(request["portable"]), source, pending], 1800)
        if not pending.stat().st_size:
            raise ValueError("Renderer returned empty output")
        extra = variants(args, pending, ffmpeg, output) if video else []
        current = json.loads(path.read_text(encoding="utf-8"))
        require_valid(current, path.parent)
        if revision(current, path.parent) != token:
            raise ValueError("Project changed while rendering. Preview the new revision.")
        publish(pending, output, overwrite)
        for staged, dest in extra:
            dest.parent.mkdir(parents=True, exist_ok=True)
            publish(staged, dest, False)
    result = {"output": str(output), "bytes": output.stat().st_size}
    if video:
        result.update(
            deliveries=[str(d) for _, d in extra],
            frames=frames,
            fps=fps,
            resolution=doc["project"]["resolution"],
            backend="FFmpeg" if ffmpeg else "AVFoundation",
        )
    else:
        receipt.touch()
        result.update(preview_id=token, times=times)
    return result


def require_valid(doc, base):
    errors = validate(doc, base)
    if errors:
        raise ValueError("\n".join(errors[:30]))


def execute(name, args):
    check_args(name, args)
    if name == "get_capabilities":
        return capabilities()
    if name == "import_asset":
        ext = Path(args["output"]).suffix.lower()
        if ext not in (".svg", ".png", ".jpg", ".jpeg"):
            raise ValueError("Use an SVG, PNG or JPEG filename")
        dest = local_path(args["output"], ext)
        if dest.exists():
            raise ValueError("Choose a fresh output path")
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            asset = Path(tmp) / ("asset" + ext)
            fetch(args["url"], asset)
            if ext == ".svg":
                try:
                    _svg(asset.name, asset.parent)
                except ET.ParseError as e:
                    raise ValueError(f"Invalid SVG: {e}") from e
            else:
                media_path(asset.parent, asset.name, "image")
            publish(asset, dest, False)
        return {"output": str(dest), "bytes": dest.stat().st_size}
    path = local_path(args["path"], ".json")
    with locked():
        if name == "create_project":
            if path.exists():
                raise ValueError("Project already exists. Use apply_scene or edit_scene.")
            doc = {key: value for key, value in args.items() if key != "path"}
            doc.setdefault("project", capabilities()["project"])
            doc.setdefault("scene", {"background": "#101010", "layers": []})
        elif name == "validate_scene":
            doc = (
                args["document"] if "document" in args else json.loads(path.read_text(encoding="utf-8"))
            )
            errors = validate(doc, path.parent)
            return {"valid": not errors, "errors": errors}
        else:
            doc = json.loads(path.read_text(encoding="utf-8"))
            require_valid(doc, path.parent)
            if name == "inspect_scene":
                if "layer_id" in args:
                    return find_layer(doc, args["layer_id"])
                return doc
            if name == "apply_scene":
                doc["scene"] = args["scene"]
                if "design" in args:
                    doc["design"] = args["design"]
            elif name == "edit_scene":
                layer = find_layer(doc, args["layer_id"])
                if "id" in args["patch"]:
                    raise ValueError("Layer IDs are stable. Omit id from the patch.")
                if any(layer is original for original in doc["scene"]["layers"]):
                    merge(layer, args["patch"])
                else:
                    overrides = doc["scene"].setdefault("overrides", {})
                    patch = overrides.setdefault(args["layer_id"], {})
                    for field, value in args["patch"].items():
                        if (
                            field == "animation"
                            and isinstance(value, dict)
                            and isinstance(patch.get(field), dict)
                        ):
                            patch[field].update(value)
                        else:
                            patch[field] = value
            else:
                return render(name, args, doc, path)
        require_valid(doc, path.parent)
        save(path, doc, replace=name != "create_project")
        return {"path": str(path), "layers": len(doc["scene"]["layers"]), "valid": True}


ERRORS = (OSError, ValueError, OverflowError, RuntimeError, subprocess.SubprocessError)


def mcp_call(params):
    try:
        name = params.get("name")
        if not isinstance(name, str):
            raise ValueError("Expected tool name")
        data = execute(name, params.get("arguments", {}))
        content = [{"type": "text", "text": json.dumps(data)}]
        if name in ("preview_frame", "preview_sheet"):
            image = Path(data["output"]).read_bytes()
            content.append(
                {"type": "image", "mimeType": "image/png", "data": base64.b64encode(image).decode()}
            )
        return {"content": content, "structuredContent": data, "isError": False}
    except ERRORS as error:
        return {"content": [{"type": "text", "text": str(error)}], "isError": True}


def serve():
    negotiated = False
    initialized = False
    for line in sys.stdin:
        response = {"jsonrpc": "2.0", "id": None}
        try:
            message = json.loads(line)
            if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                raise ValueError("Expected a JSON-RPC 2.0 object")
            method = message.get("method")
            if "id" not in message:
                if method == "notifications/initialized" and negotiated:
                    initialized = True
                continue
            response["id"] = message["id"]
            params = message.get("params", {})
            if not isinstance(params, dict):
                raise ValueError("Expected params object")
            if method == "initialize":
                negotiated = True
                initialized = False
                response["result"] = {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "motiokit", "version": VERSION},
                    "instructions": "Start with get_capabilities. Review a preview before rendering.",
                }
            elif method == "ping":
                response["result"] = {}
            elif not initialized:
                response["error"] = {"code": -32002, "message": "Initialize the server first"}
            elif method == "tools/list":
                response["result"] = {"tools": list(TOOLS.values())}
            elif method == "tools/call":
                response["result"] = mcp_call(params)
            else:
                response["error"] = {"code": -32601, "message": "Unknown method"}
        except json.JSONDecodeError as error:
            response["error"] = {"code": -32700, "message": str(error)}
        except ERRORS as error:
            response["error"] = {"code": -32600, "message": str(error)}
        print(json.dumps(response), flush=True)


def main():
    global ROOT, CACHE
    if sys.argv[1:2] == ["_rasterize"] and len(sys.argv) == 5:
        from portable import render as rasterize

        try:
            enable_libraries(Path(sys.argv[2]).resolve())
            job = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
            job["ffmpeg"] = ffmpeg_path(Path(sys.argv[2]).resolve())
            rasterize(job, sys.argv[4])
        except ERRORS as error:
            sys.exit(str(error))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, help="Explicit project root, required for MCP")
    parser.add_argument(
        "--init-workspace", action="store_true", help="Create the specified project folder"
    )
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("tool", choices=["serve", "config", "setup", *TOOLS])
    parser.add_argument("arguments", nargs="?", help="JSON, - for stdin, or a client name for config")
    options = parser.parse_args()
    if options.tool == "serve" and options.workspace is None:
        parser.error("MCP requires an explicit --workspace PATH")
    if options.workspace and "${" in str(options.workspace):
        parser.error("Unresolved host variable. Supply an explicit workspace path.")
    ROOT = (options.workspace or Path.cwd()).resolve()
    if options.tool != "setup" and ROOT in (Path(ROOT.anchor), Path.home().resolve()):
        parser.error("Choose a dedicated project directory instead of the filesystem root or home")
    if options.init_workspace:
        if not options.workspace or not options.workspace.is_absolute():
            parser.error("--init-workspace requires an absolute --workspace")
        ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not ROOT.is_dir():
        parser.error("Workspace must be an existing directory")
    try:
        if options.tool not in ("setup", "config"):
            enable_libraries(ROOT)
            CACHE = private_cache(ROOT)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    if options.tool == "serve":
        for stream in (sys.stdin, sys.stdout):
            stream.reconfigure(encoding="utf-8")
        serve()
        return
    try:
        if options.tool == "config":
            return config(options.arguments or "mcp", ROOT)
        if options.tool == "setup":
            return setup()
        args = (
            json.load(sys.stdin) if options.arguments == "-" else json.loads(options.arguments or "{}")
        )
        result = execute(options.tool, args)
        print(json.dumps(result, indent=2))
        if result.get("valid") is False:
            sys.exit(1)
    except ERRORS as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
