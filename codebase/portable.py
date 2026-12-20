"""Render the same evaluated layers on Linux, Windows and macOS through resvg."""
import base64
import math
from pathlib import Path
import sys


def artwork(layer):
    if layer["type"] != "svg":
        return None
    data = Path(layer["source"]).read_bytes()
    # An embedded SVG has its own ID namespace, including gradients and clip paths.
    return "data:image/svg+xml;base64," + base64.b64encode(data).decode("ascii")


def draw_layer(layer, pose, source):
    x, y, scale, degrees, opacity = pose
    if not scale or not opacity:
        return ""
    width, height = layer["width"], layer["height"]
    transform = f"translate({x} {y}) rotate({degrees}) scale({scale})"
    bounds = f'x="{-width/2}" y="{-height/2}" width="{width}" height="{height}"'
    if source:
        shape = f'<image {bounds} preserveAspectRatio="none" xlink:href="{source}"/>'
    elif layer["type"] == "rect":
        radius = min(layer.get("radius", 0), width / 2, height / 2)
        shape = f'<rect {bounds} rx="{radius}" fill="{layer["fill"]}"/>'
    else:
        shape = f'<ellipse rx="{width/2}" ry="{height/2}" fill="{layer["fill"]}"/>'
    return f'<g transform="{transform}" opacity="{opacity}">{shape}</g>'


def frame_svg(job, frames, sources):
    columns = job.get("columns", 1)
    width = job.get("cellWidth", job["width"])
    height = max(1, math.floor(width * job["height"] / job["width"] + 0.5))
    rows = math.ceil(len(frames) / columns)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
             f'width="{width * columns}" height="{height * rows}">']
    for index, frame in enumerate(frames):
        left, top = index % columns * width, index // columns * height
        parts.append(f'<svg x="{left}" y="{top}" width="{width}" height="{height}" '
                     f'viewBox="0 0 {job["width"]} {job["height"]}" '
                     'overflow="hidden" preserveAspectRatio="none">')
        parts.append(f'<rect width="100%" height="100%" fill="{job["background"]}"/>')
        for layer, pose, source in zip(job["layers"], frame, sources):
            parts.append(draw_layer(layer, pose, source))
        parts.append("</svg>")
    parts.append("</svg>")
    return "".join(parts)


def render(job, output):
    try:
        import resvg_py
    except ImportError as exc:
        raise RuntimeError("Portable rendering requires resvg-py. Run the setup command.") from exc

    sources = [artwork(layer) for layer in job["layers"]]
    def png(frames):
        svg = frame_svg(job, frames, sources)
        return resvg_py.svg_to_bytes(svg_string=svg, skip_system_fonts=True)

    if output == "-":
        for frame in job["frames"]:
            sys.stdout.buffer.write(png([frame]))
    else:
        Path(output).write_bytes(png(job["frames"]))
