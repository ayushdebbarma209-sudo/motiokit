"""SVG compositor shared by previews and movie frames."""

import base64
from html import escape
import math
from pathlib import Path
import sys
from media import video_frame


def uri(data, mime):
    return "data:" + mime + ";base64," + base64.b64encode(data).decode("ascii")


def artwork(layer):
    if layer["type"] not in ("image", "svg"):
        return None
    data = Path(layer["source"]).read_bytes()
    mime = "svg+xml" if layer["type"] == "svg" else ("png" if data.startswith(b"\x89PNG") else "jpeg")
    return uri(data, "image/" + mime)


def draw_layer(layer, pose, source, uid, job, children):
    x, y, scale, degrees, opacity = pose[:5]
    if not scale or not opacity:
        return ""
    style = pose[5] if len(pose) > 5 else {}
    l = {**layer, **style}
    sx, sy = scale * l.get("scaleX", 1), scale * l.get("scaleY", 1)
    transform = f"translate({x} {y}) rotate({degrees}) scale({sx} {sy})"
    w, h = max(0, l["width"]), max(0, l["height"])
    bounds = f'x="{-w / 2}" y="{-h / 2}" width="{w}" height="{h}"'
    defs = ""
    attrs = ""
    fill = l["fill"]
    if "gradient" in l:
        colors = l["gradient"]
        stops = "".join(
            f'<stop offset="{i / (len(colors) - 1)}" stop-color="{c}"/>' for i, c in enumerate(colors)
        )
        defs += f'<linearGradient id="g{uid}">{stops}</linearGradient>'
        fill = f"url(#g{uid})"
    paint = f'fill="{fill}"'
    if "stroke" in l:
        paint += f' stroke="{l["stroke"]}" stroke-width="{l["strokeWidth"]}"'
    if "mask" in l:
        defs += f'<mask id="m{uid}" maskUnits="userSpaceOnUse" x="-16384" y="-16384" width="32768" height="32768"><path fill="white" d="{l["mask"]}"/></mask>'
        attrs += f' mask="url(#m{uid})"'
    effects = ""
    if l.get("blur"):
        effects += f'<feGaussianBlur stdDeviation="{l["blur"]}"/>'
    if "shadow" in l:
        sh = l["shadow"]
        effects += (
            f'<feDropShadow dx="{sh.get("x", 0)}" dy="{sh.get("y", 6)}" stdDeviation="{sh.get("blur", 8)}" '
            f'flood-color="{sh["color"]}" flood-opacity="{sh.get("opacity", 0.4)}"/>'
        )
    if effects:
        defs += f'<filter id="f{uid}" x="-100%" y="-100%" width="300%" height="300%" color-interpolation-filters="sRGB">{effects}</filter>'
        attrs += f' filter="url(#f{uid})"'
    kind = l["type"]
    shape = ""
    if kind == "video":
        data = video_frame(job["ffmpeg"], l["source"], l["seconds"], w, h)
        if data:
            source = uri(data, "image/png")
    if source:
        shape = f'<image {bounds} preserveAspectRatio="none" xlink:href="{source}"/>'
    elif kind == "rect":
        radius = max(0, min(l.get("radius", 0), w / 2, h / 2))
        shape = f'<rect {bounds} rx="{radius}" {paint}/>'
    elif kind == "ellipse":
        shape = f'<ellipse rx="{w / 2}" ry="{h / 2}" {paint}/>'
    elif kind == "path":
        shape = f'<path transform="translate({-w / 2} {-h / 2})" d="{l["d"]}" {paint}/>'
    elif kind == "text":
        size = max(0, l["fontSize"])
        lines = l["text"].split("\n")
        for i, line in enumerate(lines):
            baseline = (0.35 + 1.2 * (i - (len(lines) - 1) / 2)) * size
            shape += (
                f'<text y="{baseline}" font-family="{escape(l["font"])}" font-size="{size}" '
                f'font-weight="{l["weight"]}" text-anchor="{l["align"]}" {paint}>{escape(line)}</text>'
            )
    return f'<defs>{defs}</defs><g transform="{transform}" opacity="{opacity}"{attrs}>{shape}{children}</g>'


def frame_svg(job, frames, sources):
    columns = job.get("columns", 1)
    width = job.get("cellWidth", job["width"])
    height = max(1, math.floor(width * job["height"] / job["width"] + 0.5))
    rows = math.ceil(len(frames) / columns)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width * columns}" height="{height * rows}">'
    ]
    groups = {}
    for i, l in enumerate(job["layers"]):
        groups.setdefault(l.get("parent"), []).append(i)
    for index, frame in enumerate(frames):
        left, top = index % columns * width, index // columns * height
        parts.append(
            f'<svg x="{left}" y="{top}" width="{width}" height="{height}" viewBox="0 0 {job["width"]} {job["height"]}" overflow="hidden" preserveAspectRatio="none">'
        )
        parts.append(
            f'<rect width="{job["width"]}" height="{job["height"]}" fill="{job["background"]}"/>'
        )

        def branch(parent, frame=frame, index=index):
            result = []
            for i in groups.get(parent, []):
                layer = job["layers"][i]
                if frame[i][4]:
                    result.append(
                        draw_layer(
                            layer, frame[i], sources[i], f"{index}_{i}", job, branch(layer["id"])
                        )
                    )
            return "".join(result)

        parts.append(branch(None))
        parts.append("</svg>")
    parts.append("</svg>")
    return "".join(parts)


def render(job, output):
    try:
        import resvg_py
    except ImportError as exc:
        raise RuntimeError(
            "Portable rendering requires resvg-py. Run setup with Python 3.10+."
        ) from exc
    sources = [artwork(layer) for layer in job["layers"]]
    text = any(layer["type"] == "text" for layer in job["layers"])

    def png(frames):
        svg = frame_svg(job, frames, sources)
        family = (
            "Helvetica"
            if sys.platform == "darwin"
            else ("Arial" if sys.platform == "win32" else "DejaVu Sans")
        )
        return resvg_py.svg_to_bytes(
            svg_string=svg, skip_system_fonts=not text, sans_serif_family=family, font_family=family
        )

    if output == "-":
        for frame in job["frames"]:
            sys.stdout.buffer.write(png([frame]))
    else:
        Path(output).write_bytes(png(job["frames"]))
