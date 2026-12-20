"""Scene instances, timing shorthand and interpolation curves."""

import math
from copy import deepcopy


def number(v, low=0, high=1e6):
    return type(v) in (int, float) and low <= v <= high


def seconds(value, bpm):
    if isinstance(value, dict) and set(value) == {"beat"} and number(value["beat"]):
        return value["beat"] * 60 / bpm
    if not number(value):
        raise ValueError("expected seconds or {beat: nonnegative number}")
    return value


def expand(scene):
    """Keep source layers editable. Compile repeaters and sub-scenes to flat IDs."""
    bpm = scene.get("bpm", 120)
    if not number(bpm, 1, 1000):
        raise ValueError("scene.bpm: expected 1–1000")
    templates = scene.get("components", {})
    if not isinstance(templates, dict):
        raise ValueError("scene.components: expected a map of layer arrays")
    result = []

    def visit(layers, prefix="", parent=None, stack=()):
        if not isinstance(layers, list) or len(stack) > 12:
            raise ValueError("expected layer array with at most 12 nested components")
        authored = set()
        for i, layer in enumerate(layers):
            if (
                not isinstance(layer, dict)
                or not isinstance(layer.get("id"), str)
                or not layer["id"].strip()
            ):
                raise ValueError(f"{prefix}layers[{i}].id: expected nonempty layer ID")
            if layer["id"] in authored and "repeat" in layer:
                raise ValueError(f"{prefix}layers[{i}].id: expected unique ID")
            authored.add(layer["id"])
            if "instanceOffset" in layer:
                raise ValueError("instanceOffset is reserved")
            repeat = layer.get("repeat", {})
            if not isinstance(repeat, dict) or set(repeat) - {"count", "stagger", "offset", "rotation"}:
                raise ValueError(f"{layer['id']}.repeat: expected count, stagger, offset or rotation")
            count = repeat.get("count", 1)
            offset = repeat.get("offset", [0, 0])
            turn = repeat.get("rotation", 0)
            if (
                type(count) != int
                or not 1 <= count <= 256
                or not number(turn, -1e6)
                or not isinstance(offset, list)
                or len(offset) != 2
                or not all(number(n, -1e6) for n in offset)
            ):
                raise ValueError(f"{layer['id']}.repeat: invalid count, rotation or offset")
            if len(result) + count > 256:
                raise ValueError("scene.layers: at most 256 expanded layers")
            for index in range(count):
                if len(result) >= 256:
                    raise ValueError("scene.layers: at most 256 expanded layers")
                item = deepcopy(layer)
                item.pop("repeat", None)
                name = prefix + item["id"] + (f"-{index + 1}" if repeat else "")
                item["id"] = name
                if "parent" in item:
                    if not isinstance(item["parent"], str):
                        raise ValueError(f"{name}.parent: expected a layer ID")
                    item["parent"] = prefix + item["parent"]
                elif parent:
                    item["parent"] = parent
                if "delay" in item or "stagger" in repeat:
                    item["delay"] = seconds(item.get("delay", 0), bpm) + index * seconds(
                        repeat.get("stagger", 0), bpm
                    )
                if "loop" in item:
                    item["loop"] = seconds(item["loop"], bpm)
                    if not item["loop"]:
                        raise ValueError(f"{name}.loop: expected positive period")
                if "animation" in item and isinstance(item["animation"], dict):
                    for keys in item["animation"].values():
                        if isinstance(keys, list):
                            for key in keys:
                                if not isinstance(key, dict):
                                    continue
                                if isinstance(key.get("time"), dict):
                                    key["time"] = seconds(key["time"], bpm)
                                if repeat:
                                    for field, step in (("time", "timeStep"), ("value", "valueStep")):
                                        if step in key:
                                            increment = key.pop(step)
                                            if not number(increment, -1e6) or not number(
                                                key.get(field), -1e6
                                            ):
                                                raise ValueError(
                                                    f"{name}.{step}: expected numeric key and increment"
                                                )
                                            key[field] += index * increment
                                            if field == "time":
                                                key[field] = round(key[field], 10)
                if repeat and (turn or any(offset)):
                    item["instanceOffset"] = [offset[0] * index, offset[1] * index, turn * index]
                result.append(item)
                if item.get("type") == "instance":
                    ref = item.pop("component", None)
                    if not isinstance(ref, str) or ref not in templates or ref in stack:
                        raise ValueError(f"{name}.component: unknown or recursive component")
                    item["type"] = "group"
                    visit(templates[ref], name + "/", name, stack + (ref,))

    visit(scene["layers"])
    ids = {item["id"]: item for item in result}
    for item in result:
        node = item
        seen = set()
        while "parent" in node:
            node = ids.get(node["parent"])
            if not node or node["id"] in seen or len(seen) > 24:
                raise ValueError(f"{item['id']}.parent: missing, cyclic or too deep")
            seen.add(node["id"])
    overrides = scene.get("overrides", {})
    if not isinstance(overrides, dict):
        raise ValueError("expected overrides by layer ID")
    for name, patch in overrides.items():
        if (
            name not in ids
            or not isinstance(patch, dict)
            or set(patch)
            - {
                "animation",
                "fill",
                "position",
                "scale",
                "opacity",
                "rotation",
                "width",
                "height",
                "radius",
                "text",
                "fontSize",
                "scaleX",
                "scaleY",
                "source",
                "stroke",
                "strokeWidth",
                "blur",
                "gradient",
                "shadow",
                "mask",
                "weight",
                "font",
                "align",
                "d",
                "progress",
                "motionPath",
            }
        ):
            raise ValueError(f"{name}: invalid override or unknown layer")
        merge(ids[name], patch)
    return result


def merge(target, patch):
    for key, value in patch.items():
        if value is None:
            target.pop(key, None)
        elif isinstance(value, dict):
            if not isinstance(target.get(key), dict):
                target[key] = {}
            merge(target[key], value)
        else:
            target[key] = deepcopy(value)


def curve(spec, t):
    if not isinstance(spec, dict) or len(spec) != 1:
        raise ValueError("expected bezier or spring")
    key, args = next(iter(spec.items()))
    if not isinstance(args, list):
        raise ValueError("expected curve parameters")
    if key == "spring" and len(args) == 2 and all(number(n, 0.1, 30) for n in args):
        decay, cycles = args

        def response(x):
            return 1 - math.exp(-decay * x) * math.cos(2 * math.pi * cycles * x)

        return response(t) / response(1)
    if (
        key != "bezier"
        or len(args) != 4
        or not all(number(n, -10, 10) for n in args)
        or not all(number(n, 0, 1) for n in args[::2])
    ):
        raise ValueError("use bezier [x1,y1,x2,y2] with x in 0–1 or spring [decay,cycles] in 0.1–30")

    def cubic(x, a, b):
        return 3 * (1 - x) ** 2 * x * a + 3 * (1 - x) * x * x * b + x**3

    lo, hi = 0, 1
    for _ in range(24):
        mid = (lo + hi) / 2
        if cubic(mid, args[0], args[2]) < t:
            lo = mid
        else:
            hi = mid
    return cubic(mid, args[1], args[3])


def point(points, t):
    work = points
    while len(work) > 1:
        work = [[a + (b - a) * t for a, b in zip(p, q)] for p, q in zip(work, work[1:])]
    return work[0]
