"""Validate Motiokit projects and evaluate them at arbitrary times in seconds."""

import math
from timeline import expand, curve, point, number
from media import media_path, audio_tracks
import re
import xml.etree.ElementTree as ET
from bisect import bisect_right
from pathlib import Path


EASINGS = {
    "linear": lambda t: t,
    "ease_in_cubic": lambda t: t**3,
    "ease_out_cubic": lambda t: 1 - (1 - t) ** 3,
    "ease_in_out_cubic": lambda t: 4 * t**3 if t < 0.5 else 1 - 4 * (1 - t) ** 3,
    "ease_out_back": lambda t: 1 + 2.70158 * (t - 1) ** 3 + 1.70158 * (t - 1) ** 2,
}
PROPERTIES = ("position", "scale", "rotation", "opacity")
EXTRA = ("scaleX", "scaleY", "width", "height", "radius", "fill", "progress", "fontSize")
TYPES = ("rect", "ellipse", "svg", "text", "path", "image", "video", "group")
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
    if not (
        isinstance(size, list)
        and len(size) == 2
        and all(type(n) is int and 2 <= n <= 4096 and n % 2 == 0 for n in size)
    ):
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
            "script",
            "style",
            "image",
            "foreignobject",
            "set",
            "discard",
            "feimage",
            "iframe",
            "audio",
            "video",
            "object",
            "embed",
            "link",
        }:
            raise ValueError(f"unsupported <{tag}> element, use static vector artwork")
        for name, value in node.attrib.items():
            attr = name.split("}")[-1].lower()
            if attr.startswith("on") or attr in ("base", "src"):
                raise ValueError(f"unsupported SVG attribute {attr}")
            if attr == "href" and not value.strip().startswith("#"):
                raise ValueError("SVG references must use local #ids")
            if (
                attr in ("style", "fill", "stroke", "filter", "mask", "clip-path", "cursor")
                or "url(" in value.lower()
            ):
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
        if not (
            isinstance(value, list) and len(value) == 2 and all(_number(n, -1e6, 1e6) for n in value)
        ):
            errors.append(f"{path}: expected [x, y] in pixels within ±1000000")
        return
    low, high = {"scale": (0, 100), "opacity": (0, 1), "rotation": (-1e6, 1e6)}[name]
    if not _number(value, low, high):
        errors.append(f"{path}: expected a number from {low} to {high}")


def _animation(animation, path, duration, errors, palette, allowed):

    if not _fields(animation, path, allowed, errors):
        return
    for name in allowed:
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
                errors.append(
                    f"{here}.time: use strictly increasing times from 0 to {duration} seconds"
                )
            else:
                previous = time
            if name == "fill":
                key["value"] = _color(key.get("value"), palette, here + ".value", errors)
            elif name in EXTRA:
                if not number(key.get("value"), 0, 1 if name == "progress" else 16384):
                    errors.append(here + ".value: invalid " + name)
            else:
                _property(name, key.get("value"), here + ".value", errors)
            easing = key.get("easing", "linear")
            if isinstance(easing, dict):
                try:
                    curve(easing, 0.5)
                except ValueError as e:
                    errors.append(f"{here}.easing: {e}")
            elif not isinstance(easing, str) or easing not in EASINGS:
                errors.append(f"{here}.easing: choose from {', '.join(EASINGS)}")


def _prepare(doc, base_dir):
    errors = []
    if not _fields(doc, "document", ("project", "design", "scene"), errors):
        return errors, None
    duration = _project(doc.get("project"), errors)
    palette = _palette(doc["design"], errors) if "design" in doc else {}
    scene = doc.get("scene")
    if not _fields(
        scene, "scene", ("background", "layers", "bpm", "components", "audio", "overrides"), errors
    ):
        return errors, None
    background = _color(scene.get("background"), palette, "scene.background", errors)
    layers = scene.get("layers")
    if not isinstance(layers, list) or len(layers) > 256:
        errors.append("scene.layers: expected an array of up to 256 layers")
        return errors, None
    try:
        layers = expand(scene)
    except ValueError as e:
        return errors + [f"scene.layers: {e}"], None
    try:
        audio = audio_tracks(scene.get("audio", []), base_dir)
    except (ValueError, OSError) as e:
        return errors + [f"scene.audio: {e}"], None
    rich = False
    if duration and round(duration * doc["project"]["fps"]) * len(layers) > MAX_SAMPLES:
        errors.append(
            f"scene.layers: reduce layer count or duration to at most {MAX_SAMPLES} layer-frames"
        )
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
        if kind not in TYPES:
            errors.append(f"{path}.type: expected one of {TYPES}")
            continue
        allowed = [
            "id",
            "type",
            "animation",
            "parent",
            "delay",
            "loop",
            "instanceOffset",
            "scaleX",
            "scaleY",
            *PROPERTIES,
        ]
        anim = [*PROPERTIES, "scaleX", "scaleY"]
        item = {"id": name, "type": kind, "fill": "#000000"}
        width, height = layer.get("width"), layer.get("height")
        if kind not in ("group", "text"):
            allowed.extend(["width", "height"])
            anim.extend(["width", "height"])
        else:
            width = height = 1
        if "parent" in layer:
            item["parent"] = layer["parent"]
        for axis in ("scaleX", "scaleY"):
            if not number(layer.get(axis, 1), 0, 100):
                errors.append(path + "." + axis + ": expected 0 to 100")
        if "motionPath" in layer:
            allowed.extend(["motionPath", "progress"])
            anim.append("progress")
            points = layer["motionPath"]
            if (
                not isinstance(points, list)
                or not 2 <= len(points) <= 4
                or not number(layer.get("progress", 0), 0, 1)
            ):
                errors.append(path + ".motionPath: use 2–4 points and progress from 0 to 1")
            else:
                for pt in points:
                    _property("position", pt, path + ".motionPath", errors)
        for field in ("blur", "shadow", "mask"):
            allowed.append(field)
            if field in layer:
                item[field] = layer[field]
        if not number(item.get("blur", 0), 0, 128):
            errors.append(path + ".blur: expected 0–128")
        if "shadow" in layer and _fields(
            item["shadow"], path + ".shadow", ("x", "y", "blur", "color", "opacity"), errors
        ):
            sh = item["shadow"]
            sh["color"] = _color(sh.get("color", "#000000"), palette, path + ".shadow.color", errors)
            if not (
                number(sh.get("x", 0), -4096, 4096)
                and number(sh.get("y", 6), -4096, 4096)
                and number(sh.get("blur", 8), 0, 128)
                and number(sh.get("opacity", 0.4), 0, 1)
            ):
                errors.append(path + ".shadow: invalid offset, opacity or blur")

        def valid_path(d):
            return (
                isinstance(d, str)
                and len(d) <= 65536
                and re.fullmatch(r"[Mm][0-9MmLlHhVvCcSsQqTtAaZzEe+.,\s-]+", d)
            )

        if "mask" in layer and not valid_path(layer["mask"]):
            errors.append(path + ".mask: expected SVG path data")
        if kind == "path":
            allowed.append("d")
            item["d"] = layer.get("d")
            if not valid_path(item["d"]):
                errors.append(path + ".d: expected SVG path data")
        if kind == "text":
            allowed.extend(["text", "font", "fontSize", "weight", "align"])
            anim.append("fontSize")
            for field, default in dict(
                text="", font="sans-serif", fontSize=64, weight=400, align="middle"
            ).items():
                item[field] = layer.get(field, default)
            if not _name(item["text"]) or len(item["text"]) > 8192:
                errors.append(path + ".text: expected 1–8192 characters")
            if (
                not _name(item["font"])
                or not number(item["fontSize"], 1, 4096)
                or not number(item["weight"], 100, 900)
                or item["align"] not in ("start", "middle", "end")
            ):
                errors.append(path + ": invalid font, fontSize, weight or align")
        if kind in ("image", "video"):
            allowed.append("source")
            try:
                item["source"] = media_path(base_dir, layer.get("source"), kind)
            except (ValueError, OSError) as e:
                errors.append(f"{path}.source: {e}")
            if kind == "video":
                allowed.append("trim")
                if not number(layer.get("trim", 0)):
                    errors.append(path + ".trim: expected nonnegative seconds")
        elif kind == "group":
            pass
        elif kind == "svg":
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
            allowed.extend(["fill", "gradient", "stroke", "strokeWidth"])
            anim.append("fill")
            if "stroke" in layer:
                item["stroke"] = _color(layer["stroke"], palette, path + ".stroke", errors)
                item["strokeWidth"] = layer.get("strokeWidth", 1)
                if not number(item["strokeWidth"], 0, 4096):
                    errors.append(path + ".strokeWidth: invalid width")
            if "gradient" in layer:
                grad = layer["gradient"]
                if not isinstance(grad, list) or not 2 <= len(grad) <= 16:
                    errors.append(path + ".gradient: expected 2–16 colors")
                else:
                    item["gradient"] = [_color(c, palette, path + ".gradient", errors) for c in grad]
                if isinstance(layer.get("animation"), dict) and "fill" in layer["animation"]:
                    errors.append(path + ".gradient: remove fill animation")

            item["fill"] = _color(
                layer.get("fill", "#000000" if "gradient" in layer else None),
                palette,
                path + ".fill",
                errors,
            )
        if kind == "rect":
            allowed.append("radius")
            anim.append("radius")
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
        tracks = layer.get("animation", {})
        _animation(tracks, path + ".animation", duration, errors, palette, anim)
        rich |= (
            kind not in ("rect", "ellipse", "svg")
            or bool(
                set(layer)
                & {
                    "parent",
                    "scaleX",
                    "scaleY",
                    "gradient",
                    "stroke",
                    "motionPath",
                    "shadow",
                    "mask",
                    "blur",
                }
            )
            or isinstance(tracks, dict)
            and bool(set(tracks) & set(EXTRA))
        )
        prepared.append(item)
    return errors, dict(layers=prepared, background=background, raw=layers, rich=rich, audio=audio)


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
    easing = end.get("easing", "linear")
    weight = curve(easing, progress) if isinstance(easing, dict) else EASINGS[easing](progress)
    left, right = start["value"], end["value"]
    if isinstance(left, str):
        return "#" + "".join(
            f"{min(255, max(0, round(int(left[i : i + 2], 16) * (1 - weight) + int(right[i : i + 2], 16) * weight))):02X}"
            for i in (1, 3, 5)
        )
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
    layers = result.pop("raw")
    if not times or len(times) * max(1, len(layers)) > MAX_SAMPLES:
        raise ValueError("provide at least one time and at most 500000 layer-frames")
    if any(not _number(t, 0, project["duration"]) for t in times):
        raise ValueError("preview times must lie within project duration")
    result.update(width=width, height=height, fps=project["fps"])
    defaults = dict(position=[width / 2, height / 2], scale=1, rotation=0, opacity=1)
    frames = [[] for _ in times]
    by_id = {l["id"]: l for l in layers}
    for layer in layers:
        tracks = {
            prop: ([k["time"] for k in keys], keys) for prop, keys in layer.get("animation", {}).items()
        }
        base = {key: layer.get(key, value) for key, value in defaults.items()}
        if "parent" in layer:
            base["position"] = layer.get("position", [0, 0])
        ancestry = [layer]
        while "parent" in ancestry[-1]:
            ancestry.append(by_id[ancestry[-1]["parent"]])
        dx, dy, turn = layer.get("instanceOffset", [0, 0, 0])
        for frame, seconds in zip(frames, times):
            local = seconds
            for ancestor in reversed(ancestry):
                local -= ancestor.get("delay", 0)
                if local >= 0 and "loop" in ancestor:
                    local %= ancestor["loop"]
            state = base.copy()
            for prop, track in tracks.items():
                state[prop] = _sample(track, local)
            x, y = state["position"]
            if "motionPath" in layer:
                x, y = point(
                    layer["motionPath"], max(0, min(1, state.get("progress", layer.get("progress", 0))))
                )
            opacity = min(1, max(0, state["opacity"])) if local >= 0 else 0
            pose = [x + dx, y + dy, max(0, state["scale"]), state["rotation"] + turn, opacity]
            if result["rich"]:
                style = {k: state[k] for k in EXTRA if k in state}
                for axis in ("scaleX", "scaleY"):
                    style[axis] = max(0, style.get(axis, layer.get(axis, 1)))
                if layer["type"] == "video":
                    style["seconds"] = local + layer.get("trim", 0)
                pose.append(style)
            frame.append(pose)
    result["frames"] = frames
    return result
