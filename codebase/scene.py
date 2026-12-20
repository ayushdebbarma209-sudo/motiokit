"""Validate Motiokit projects and evaluate them at arbitrary times in seconds."""

import math
import re
import xml.etree.ElementTree as ET
from bisect import bisect_right
from pathlib import Path


EASINGS = {
    "linear": lambda t: t,
    "ease_in_cubic": lambda t: t**3,
    "ease_out_cubic": lambda t: 1 - (1 - t)**3,
    "ease_in_out_cubic": lambda t: 4 * t**3 if t < 0.5 else 1 - 4 * (1 - t)**3,
    "ease_out_back": lambda t: 1 + 2.70158 * (t - 1)**3 + 1.70158 * (t - 1)**2,
}
PROPERTIES = ("position", "scale", "rotation", "opacity")
COLOR = re.compile(r"#[0-9a-fA-F]{6}")
MAX_SVG_BYTES = 8 * 1024 * 1024
MAX_SAMPLES = 500_000


def _number(value, low, high):
    # Exclude booleans, NaN and infinities, including in hand-edited JSON.
    return type(value) in (int, float) and low <= value <= high


def _name(value):
    return isinstance(value, str) and bool(value.strip())


def _fields(obj, path, allowed, errors):
    if not isinstance(obj, dict):
        errors.append(f"{path}: expected an object")
        return False
    for key in obj:
        if key not in allowed:
            errors.append(f"{path}.{key}: unsupported field")
    return True


def _project(project, errors):
    if not _fields(project, "project", ("name", "resolution", "fps", "duration"), errors):
        return 0
    if not _name(project.get("name")):
        errors.append("project.name: expected a nonempty string")
    size = project.get("resolution")
    if not (isinstance(size, list) and len(size) == 2 and
            all(type(n) is int and 2 <= n <= 4096 and n % 2 == 0 for n in size)):
        errors.append("project.resolution: expected [width, height] in even pixels from 2 to 4096")
    fps, duration = project.get("fps"), project.get("duration")
    if type(fps) is not int or not 1 <= fps <= 120:
        errors.append("project.fps: expected an integer from 1 to 120")
        return 0
    if not _number(duration, 0, 600) or duration == 0:
        errors.append("project.duration: expected more than 0 and at most 600 seconds")
        return 0
    frames = duration * fps
    if not 1 <= round(frames) <= 18_000 or abs(frames - round(frames)) > 1e-7:
        errors.append("project.duration: duration × fps must produce 1 to 18000 whole frames")
    return duration


def _palette(design, errors):
    if not _fields(design, "design", ("name", "palette"), errors):
        return {}
    if not _name(design.get("name")):
        errors.append("design.name: expected a nonempty string")
    colors = design.get("palette")
    if not isinstance(colors, dict):
        errors.append("design.palette: expected a map of token names to #RRGGBB colors")
        return {}
    for key, value in colors.items():
        if not _name(key) or key.startswith("$"):
            errors.append(f"design.palette.{key}: use a nonempty token name without a leading $")
        if not isinstance(value, str) or not COLOR.fullmatch(value):
            errors.append(f"design.palette.{key}: expected #RRGGBB")
    return colors


def _color(value, palette, path, errors):
    if isinstance(value, str):
        if COLOR.fullmatch(value):
            return value
        if value.startswith("$") and value[1:] in palette:
            return palette[value[1:]]
    errors.append(f"{path}: expected #RRGGBB or a $token defined in design.palette")


def _svg(source, base_dir):
    """Read a self-contained static SVG and determine its intrinsic dimensions."""
    if not _name(source) or Path(source).is_absolute() or Path(source).suffix.lower() != ".svg":
        raise ValueError("expected a project-relative .svg path")
    root = Path(base_dir).resolve()
    path = (root / source).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("expected an existing SVG inside the project folder")
    with path.open("rb") as stream:
        data = stream.read(MAX_SVG_BYTES + 1)
    if len(data) > MAX_SVG_BYTES:
        raise ValueError("SVG exceeds 8 MiB")
    text = data.decode("utf-8-sig")
    if re.search(r"<!DOCTYPE|<\?xml-stylesheet|\x00", text, re.I):
        raise ValueError("use a UTF-8 SVG without a doctype or external stylesheet")
    svg = ET.fromstring(text)
    if svg.tag not in ("svg", "{http://www.w3.org/2000/svg}svg"):
        raise ValueError("expected an SVG root element")
    for node in svg.iter():
        tag = node.tag.split("}")[-1].lower()
        if tag.startswith("animate") or tag in {
            "script", "style", "image", "foreignobject", "set", "discard", "feimage",
            "iframe", "audio", "video", "object", "embed", "link",
        }:
            raise ValueError(f"unsupported <{tag}> element, use static vector artwork")
        for name, value in node.attrib.items():
            attr = name.split("}")[-1].lower()
            if attr.startswith("on") or attr in ("base", "src"):
                raise ValueError(f"unsupported SVG attribute {attr}")
            if attr == "href" and not value.strip().startswith("#"):
                raise ValueError("SVG references must use local #ids")
            if attr in ("style", "fill", "stroke", "filter", "mask", "clip-path", "cursor") or "url(" in value.lower():
                local = re.sub(r"""url\(\s*['"]?#[\w.:-]+['"]?\s*\)""", "", value, flags=re.I)
                if re.search(r"url\s*\(|@|\\|/\*", local, flags=re.I):
                    raise ValueError("use local SVG paint references such as url(#gradient)")
    viewbox = svg.get("viewBox", "").strip()
    if viewbox:
        values = [float(v) for v in re.split(r"[\s,]+", viewbox)]
        if len(values) != 4 or not all(map(math.isfinite, values)) or min(values[2:]) <= 0:
            raise ValueError("expected a finite viewBox with positive width and height")
        return str(path), values[2], values[3]
    sizes = []
    for key in ("width", "height"):
        value = svg.get(key, "").strip().removesuffix("px")
        sizes.append(float(value) if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) else None)
    return str(path), *sizes


def _property(name, value, path, errors):
    if name == "position":
        if not (isinstance(value, list) and len(value) == 2 and
                all(_number(n, -1e6, 1e6) for n in value)):
            errors.append(f"{path}: expected [x, y] in pixels within ±1000000")
        return
    low, high = {"scale": (0, 100), "opacity": (0, 1), "rotation": (-1e6, 1e6)}[name]
    if not _number(value, low, high):
        errors.append(f"{path}: expected a number from {low} to {high}")


def _animation(animation, path, duration, errors):
    if not _fields(animation, path, PROPERTIES, errors):
        return
    for name in PROPERTIES:
        if name not in animation:
            continue
        track = animation[name]
        if not isinstance(track, list) or not 1 <= len(track) <= 2000:
            errors.append(f"{path}.{name}: expected 1 to 2000 keyframes")
            continue
        previous = -1
        for index, key in enumerate(track):
            here = f"{path}.{name}[{index}]"
            if not _fields(key, here, ("time", "value", "easing"), errors):
                continue
            time = key.get("time")
            if not _number(time, 0, duration) or time <= previous:
                errors.append(f"{here}.time: use strictly increasing times from 0 to {duration} seconds")
            else:
                previous = time
            _property(name, key.get("value"), here + ".value", errors)
            easing = key.get("easing", "linear")
            if not isinstance(easing, str) or easing not in EASINGS:
                errors.append(f"{here}.easing: choose from {', '.join(EASINGS)}")


def _prepare(doc, base_dir):
    errors = []
    if not _fields(doc, "document", ("project", "design", "scene"), errors):
        return errors, None
    duration = _project(doc.get("project"), errors)
    palette = _palette(doc["design"], errors) if "design" in doc else {}
    scene = doc.get("scene")
    if not _fields(scene, "scene", ("background", "layers"), errors):
        return errors, None
    background = _color(scene.get("background"), palette, "scene.background", errors)
    layers = scene.get("layers")
    if not isinstance(layers, list) or len(layers) > 256:
        errors.append("scene.layers: expected an array of up to 256 layers")
        return errors, None
    if duration and round(duration * doc["project"]["fps"]) * len(layers) > MAX_SAMPLES:
        errors.append(f"scene.layers: reduce layer count or duration to at most {MAX_SAMPLES} layer-frames")
    ids = set()
    assets = {}
    prepared = []
    for index, layer in enumerate(layers):
        path = f"scene.layers[{index}]"
        if not isinstance(layer, dict):
            errors.append(f"{path}: expected a layer object")
            continue
        name, kind = layer.get("id"), layer.get("type")
        if not _name(name) or name in ids:
            errors.append(f"{path}.id: expected a unique nonempty string")
        else:
            ids.add(name)
        if kind not in ("rect", "ellipse", "svg"):
            errors.append(f"{path}.type: choose rect, ellipse or svg")
            continue
        allowed = ["id", "type", "width", "height", "animation", *PROPERTIES]
        item = {"id": name, "type": kind, "fill": "#000000"}
        width, height = layer.get("width"), layer.get("height")
        if kind == "svg":
            allowed.append("source")
            source = layer.get("source")
            try:
                if not _name(source):
                    raise ValueError("expected a project-relative .svg path")
                if source not in assets:
                    assets[source] = _svg(source, base_dir)
                item["source"], native_width, native_height = assets[source]
                width = layer.get("width", native_width)
                height = layer.get("height", native_height)
            except (ValueError, OSError, RuntimeError, ET.ParseError) as exc:
                errors.append(f"{path}.source: {exc}")
        else:
            allowed.append("fill")
            item["fill"] = _color(layer.get("fill"), palette, path + ".fill", errors)
        if kind == "rect":
            allowed.append("radius")
            item["radius"] = layer.get("radius", 0)
            if not _number(item["radius"], 0, 16384):
                errors.append(f"{path}.radius: expected a number from 0 to 16384")
        _fields(layer, path, allowed, errors)
        for key, value in (("width", width), ("height", height)):
            if not _number(value, 0, 16384) or value == 0:
                errors.append(f"{path}.{key}: expected a positive size up to 16384 pixels")
            item[key] = value
        for prop in PROPERTIES:
            if prop in layer:
                _property(prop, layer[prop], f"{path}.{prop}", errors)
        _animation(layer.get("animation", {}), path + ".animation", duration, errors)
        prepared.append(item)
    return errors, {"layers": prepared, "background": background}


def validate(doc, base_dir: Path) -> list[str]:
    """Return actionable field errors without modifying the supplied document."""
    return _prepare(doc, base_dir)[0]


def _sample(track, seconds):
    times, keys = track
    index = bisect_right(times, seconds)
    if index == 0:
        return keys[0]["value"]
    if index == len(keys) or times[index - 1] == seconds:
        return keys[index - 1]["value"]
    start, end = keys[index - 1], keys[index]
    progress = (seconds - start["time"]) / (end["time"] - start["time"])
    weight = EASINGS[end.get("easing", "linear")](progress)
    left, right = start["value"], end["value"]
    if isinstance(left, list):
        return [x + (y - x) * weight for x, y in zip(left, right)]
    return left + (right - left) * weight


def build_input(doc, base_dir: Path, times: list[float]) -> dict:
    """Compile a validated project into geometry and independently seekable frames."""
    errors, result = _prepare(doc, base_dir)
    if errors:
        raise ValueError("\n".join(errors))
    project = doc["project"]
    width, height = project["resolution"]
    layers = doc["scene"]["layers"]
    if not times or len(times) * max(1, len(layers)) > MAX_SAMPLES:
        raise ValueError("provide at least one time and at most 500000 layer-frames")
    if any(not _number(t, 0, project["duration"]) for t in times):
        raise ValueError("preview times must lie within project duration")
    result.update(width=width, height=height, fps=project["fps"])
    defaults = dict(position=[width / 2, height / 2], scale=1, rotation=0, opacity=1)
    frames = [[] for _ in times]
    for layer in layers:
        tracks = {prop: ([k["time"] for k in keys], keys)
                  for prop, keys in layer.get("animation", {}).items()}
        base = {key: layer.get(key, value) for key, value in defaults.items()}
        for frame, seconds in zip(frames, times):
            state = base.copy()
            for prop, track in tracks.items():
                state[prop] = _sample(track, seconds)
            # Back easing may temporarily overshoot the legal opacity and scale ranges.
            opacity = min(1, max(0, state["opacity"]))
            frame.append([*state["position"], max(0, state["scale"]), state["rotation"], opacity])
    result["frames"] = frames
    return result
