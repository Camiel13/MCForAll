"""Models from a file: a project of Blockbench (.bbmodel), or the geometry and clips of Bedrock and GeckoLib (.geo.json, .animation.json). They become an ordinary Model.

Both are read into the way of the geometry files, which is that of the IR. A project of Blockbench has east at +X, so x changes sign, and with it turns around y; and turns around x, because the files count those the other way.
"""
import base64
import binascii
import io
import json
import math
import re
from pathlib import Path

import numpy as np

from ..errors import McfaError
from .geometry import FACES
from .molang import Formula, number

RATE = 20                      # moments per second of a clip with curves or formulas
JUMP = 0.001                   # seconds in which something is there at once
STEPS = (1, 2, 4)              # texels for each one of the file, when a face begins in the middle of one
NOT_BOXES = {"mesh": "meshes", "spline_mesh": "splines", "texture_mesh": "texture meshes", "billboard": "billboards", "armature": "armatures", "armature_bone": "bones of an armature"}


class Art:
    """The material of one face: a piece of the texture, texel by texel. texels: how many, so that nothing is made larger or smaller."""

    def __init__(self, picture: np.ndarray, glow: "np.ndarray | None"):
        self.picture, self.glow = picture.astype(np.float32), None if glow is None else glow.astype(np.float32)
        self.texels = (picture.shape[1], picture.shape[0])

    def __call__(self, p):
        return self.picture if self.glow is None else (self.picture, self.glow)


class Told:
    """What cannot come along: (what, what to do), each one once with how often."""

    def __init__(self):
        self.all: dict[tuple, list] = {}

    def __call__(self, what: str, fix: str, name: str = ""):
        self.all.setdefault((what, fix), []).append(name)

    def lines(self) -> list[tuple[str, str]]:
        out = []
        for (what, fix), names in self.all.items():
            names = [n for n in dict.fromkeys(names) if n]
            out.append((what + (f": {', '.join(names[:6])}{f' and {len(names) - 6} more' if len(names) > 6 else ''}" if names else ""), fix))
        return out


def _json(path: Path, where: str) -> dict:
    if not path.is_file():
        raise McfaError(where, f"{path.name} does not exist", "give the path from the folder of the project, such as models/fox.bbmodel")
    try:
        out = json.loads(re.sub(r"^\s*//.*$", "", path.read_text("utf-8-sig"), flags=re.M))
        if not isinstance(out, dict):
            raise ValueError("no object")
        return out
    except ValueError as e:                            # a mistake in JSON, or no text at all
        raise McfaError(where, f"{path.name} cannot be read: {e}", "save it again in Blockbench, as a project (.bbmodel) or as Bedrock geometry") from None


def _picture(data, where: str, name: str) -> np.ndarray:
    from PIL import Image
    try:
        return np.asarray(Image.open(data).convert("RGBA"))
    except (OSError, ValueError):
        raise McfaError(where, f"the picture {name} cannot be read", "use a .png") from None


def _clean(name: str, used: set, small: bool = False) -> str:
    """A name with only letters, digits and _, that is not there yet. Bedrock sees no difference between large and small letters."""
    name = re.sub(r"[^A-Za-z0-9_]+", "_", str(name)).strip("_") or "part"
    name, n = name.lower() if small else name, 2
    out = name
    while out.lower() in used:
        out, n = f"{name}_{n}", n + 1
    used.add(out.lower())
    return out


def _three(value, other=(0.0, 0.0, 0.0)) -> tuple:
    return tuple(float(v) for v in value) if value is not None else tuple(other)


def _box_uv(at, size, mirror: bool) -> dict:
    """Where the faces of a box are when they lie around each other in the texture: face -> (left, top, right, bottom)."""
    (u, v), (w, h, d) = at, (math.floor(s + 1e-6) for s in size)
    out = {"up": (u + d, v, u + d + w, v + d), "down": (u + d + w, v + d, u + d + 2 * w, v), "east": (u, v + d, u + d, v + d + h), "north": (u + d, v + d, u + d + w, v + d + h),
           "west": (u + d + w, v + d, u + 2 * d + w, v + d + h), "south": (u + 2 * d + w, v + d, u + 2 * d + 2 * w, v + d + h)}
    if mirror:
        out["east"], out["west"] = out["west"], out["east"]
        out = {f: (c, b, a, e) for f, (a, b, c, e) in out.items()}
    return out


def _cut(sheet: np.ndarray, rect, turn: int) -> np.ndarray:
    """A piece of a texture, (left, top, right, bottom) in texels, that may run backwards. turn: quarters clockwise."""
    ways = []
    for a, b in ((rect[0], rect[2]), (rect[1], rect[3])):
        fine = next((k for k in STEPS if all(abs(v * k - round(v * k)) < 0.02 for v in (a, b))), STEPS[-1])
        n = max(1, round(abs(b - a) * fine))
        ways.append(np.floor(a + (np.arange(n) + 0.5) / n * (b - a)).astype(int))
    return np.rot90(sheet[ways[1] % sheet.shape[0]][:, ways[0] % sheet.shape[1]], -turn)


class Sheets:
    """The textures of a file. uv: how many of the units of the file go in the width and the height of each."""

    def __init__(self, told: Told):
        self.all: list[tuple[str, np.ndarray, tuple, bool]] = []             # name, picture, uv, gives light
        self.glow: "np.ndarray | None" = None
        self.one: "int | None" = None                                        # all faces take this one
        self.told = told

    def art(self, which: int, rect, turn: int, light: float) -> Art:
        name, sheet, uv, shines = self.all[self.one if self.one is not None else min(which, len(self.all) - 1)]
        high, wide = sheet.shape[:2]
        rect = [v * n / of for v, n, of in zip(rect, (wide, high) * 2, tuple(uv) * 2)]
        picture = _cut(sheet, rect, turn)
        if ((picture[..., 3] > 40) & (picture[..., 3] < 215)).any():
            self.told("half see-through pixels are drawn solid", "leave a pixel out or make it full in the texture; the game draws creatures with whole pixels", name)
        glow = None
        if self.glow is not None:
            of = self.glow.shape
            lit = _cut(self.glow, [v * a / b for v, a, b in zip(rect, (of[1], of[0]) * 2, (wide, high) * 2)], turn)
            if lit.shape[:2] == picture.shape[:2]:
                glow = lit[..., :3] * (lit[..., 3:] / 255.0)
        if shines or light:
            glow = np.maximum(picture[..., :3] * (picture[..., 3:] > 25) * (1.0 if shines else light), 0 if glow is None else glow)
        return Art(picture, glow if glow is not None and glow.any() else None)


def _curve(keys: list, loop: bool, length: float) -> list:
    """[(time, (x, y, z))] with straight lines between. keys: dicts with time, before, after (three numbers or formulas each), way, and the handles of a bezier curve; sorted."""
    def value(three, t):
        return tuple(v.at(t) if isinstance(v, Formula) else v for v in three)

    def spline(a, b, c, d, u):                         # as THREE.SplineCurve
        p, q = (c - a) / 2, (d - b) / 2
        return (2 * b - 2 * c + p + q) * u ** 3 + (-3 * b + 3 * c - 2 * p - q) * u ** 2 + p * u + b

    def bezier(k, m, i, t):
        gap = m["time"] - k["time"]
        right = (max(0.0, min(gap, k["right"][0][i])), k["right"][1][i]) if k["way"] == "bezier" else (0.0, 0.0)
        left = (max(-gap, min(0.0, m["left"][0][i])), m["left"][1][i]) if m["way"] == "bezier" else (0.0, 0.0)
        a, b = value(k["after"], t)[i], value(m["before"], t)[i]
        xs, ys = (0.0, right[0], gap + left[0], gap), (a, a + right[1], b + left[1], b)

        def at(p, u):
            return (1 - u) ** 3 * p[0] + 3 * (1 - u) ** 2 * u * p[1] + 3 * (1 - u) * u * u * p[2] + u ** 3 * p[3]
        low, high = 0.0, 1.0
        for _ in range(30):
            middle = (low + high) / 2
            low, high = (middle, high) if at(xs, middle) < t - k["time"] else (low, middle)
        return at(ys, (low + high) / 2)
    out = []

    def put(t, v):
        t = max(0.0, min(length, t))
        if out and t <= out[-1][0]:
            t = out[-1][0] + JUMP
        if t <= length + 1e-9:
            out.append((round(t, 4), v))
    first, last = keys[0], keys[-1]
    if any(isinstance(v, Formula) for v in first["before"]):
        for i in range(math.ceil(first["time"] * RATE)):
            put(i / RATE, value(first["before"], i / RATE))
    put(first["time"], value(first["before"], first["time"]))
    for n, (k, m) in enumerate(zip(keys, keys[1:])):
        t0, t1 = k["time"], m["time"]
        if value(k["after"], t0) != value(k["before"], t0):
            put(t0 + JUMP, value(k["after"], t0))
        formulas = any(isinstance(v, Formula) for v in (*k["after"], *m["before"]))
        count = max(1, math.ceil((t1 - t0) * RATE))
        if k["way"] == "step":
            for i in range(1, count) if formulas else ():
                put(t0 + (t1 - t0) * i / count, value(k["after"], t0 + (t1 - t0) * i / count))
            put(t1 - JUMP, value(k["after"], t1))
            put(t1, value(m["before"], t1))
            continue
        curved = {k["way"], m["way"]} & {"catmullrom", "bezier"}
        a = keys[n - 1] if n else keys[-2] if loop and len(keys) >= 3 else None
        d = keys[n + 2] if n + 2 < len(keys) else keys[1] if loop and len(keys) >= 3 else None
        for i in range(1, count) if curved or formulas else ():
            t = t0 + (t1 - t0) * i / count
            p, q = value(k["after"], t), value(m["before"], t)
            if "catmullrom" in curved:
                before = value(a["after"], t) if a and k["after"] == k["before"] else p
                then = value(d["before"], t) if d and m["after"] == m["before"] else q
                put(t, tuple(spline(*four, i / count) for four in zip(before, p, q, then)))
            elif curved:
                put(t, tuple(bezier(k, m, j, t) for j in range(3)))
            else:
                put(t, tuple(x + (y - x) * i / count for x, y in zip(p, q)))
        put(t1, value(m["before"], t1))
    if value(last["after"], last["time"]) != value(last["before"], last["time"]):
        put(last["time"] + JUMP, value(last["after"], last["time"]))
    if any(isinstance(v, Formula) for v in last["after"]):
        for i in range(1, math.ceil((length - last["time"]) * RATE) + 1):
            t = min(length, last["time"] + i / RATE)
            put(t, value(last["after"], t))
    return out


def _placeholders(text) -> dict:
    """What Blockbench itself takes for names in formulas, such as "degrees=180"."""
    out = {}
    for line in (text or "").splitlines():
        name, is_, value = line.partition("=")
        try:
            made = number(value) if is_ else None
        except ValueError:                             # a slider or a switch: only for looking
            continue
        if made is not None:
            out[name.strip().lower()] = made.at if isinstance(made, Formula) else (lambda t, v=made: v)
    return out


def _key(time, points, way, told, what, signs=(1, 1, 1), handles=None, known=None) -> dict:
    """points: one or two of three values: just before the moment, and from then on."""
    def read(three):
        out = []
        for v, sign in zip(three, signs):
            try:
                v = number(v, known)
            except ValueError as e:
                told("a formula cannot be read, and counts as 0", "write that movement in Python: model.find_clip(name).add(bone, rotate=lambda t: ...)", f"{what} ({e})")
                v = 0.0
            if isinstance(v, Formula):
                if v.unknown:
                    told("formulas ask for what only their own game knows; that counts as 0", "write that movement in Python, or with behavior", ", ".join(sorted(v.unknown)))
                if sign < 0:
                    v.at = (lambda t, at=v.at: -at(t))
            else:
                v = v * sign + 0.0
            out.append(v)
        return tuple(out)
    made = [read(p) for p in points[:2]]
    zero = ((0.0,) * 3, (0.0,) * 3)
    left, right = handles or (zero, zero)
    return {"time": max(0.0, float(time)), "before": made[0], "after": made[-1], "way": way if way in ("step", "catmullrom", "bezier") else "linear", "left": left, "right": right}


def _clip(model, name: str, length: float, loop, tracks: dict, names: dict, told: Told):
    """tracks: {(bone as the file calls it, channel): keys}."""
    last = max([k["time"] for keys in tracks.values() for k in keys], default=0.0)
    length = float(length or 0) or last or 1.0
    clip = model.clip(name, round(length, 4), loop)
    for (bone, channel), keys in tracks.items():
        if bone not in names:
            told("clips move bones that the model does not have", "that movement is left out", bone)
            continue
        keys = sorted({round(k["time"], 4): k for k in keys if k["time"] <= length + 1e-6}.values(), key=lambda k: k["time"])
        if keys:
            line = _curve(keys, loop is True, length)
            if channel == "scale":                     # a part that is away is a speck, so that the game can still work out its light
                back = any(not isinstance(v, Formula) and v < 0 for k in keys for three in (k["before"], k["after"]) for v in three)          # inside out on purpose, and not a curve that goes too far
                line = [(t, tuple(v if v >= 0.001 or back and v <= -0.001 else 0.001 for v in three)) for t, three in line]
            rest = 1.0 if channel == "scale" else 0.0
            if any(abs(v - rest) > 1e-6 for _, three in line for v in three):
                getattr(clip, {"rotation": "rotate", "position": "move", "scale": "scale"}[channel])(names[bone], dict(line))


def _clip_names(all_: list[str]) -> dict[str, str]:
    """animation.fox.walk -> walk, unless two would be called the same."""
    short = {n: n.split(".")[-1] for n in all_}
    used: set = set()
    return {n: _clean(s if list(short.values()).count(s) == 1 else n.removeprefix("animation."), used, small=True) for n, s in short.items()}


def _project(model, data: dict, sheets: Sheets, told: Told, path: Path, where: str, texture) -> dict:
    """A project of Blockbench. Gives {name of a bone in clips: name in the model}."""
    from .builder import Box
    meta = data.get("meta") or {}
    form, version = meta.get("model_format", "free"), tuple(int(n) for n in re.findall(r"\d+", str(meta.get("format_version", "4.0")))[:2])
    size = data.get("resolution") or {}
    whole = (float(size.get("width") or 16), float(size.get("height") or 16))
    for t in data.get("textures") or []:
        source = t.get("source") or ""
        name = t.get("name") or "texture"
        if source.startswith("data:") and "," in source:
            try:
                picture = _picture(io.BytesIO(base64.b64decode(source.split(",", 1)[1])), where, name)
            except binascii.Error:
                raise McfaError(where, f"the picture {name} in it cannot be read", "save the project again in Blockbench") from None
        else:
            spots = [path.parent / p for p in (t.get("relative_path"), name) if p]
            found = next((p for p in spots if p.is_file()), None)
            if found is None:
                raise McfaError(where, f"its texture {name} is not in the file", f"put {name} beside {path.name}, or give texture=")
            picture = _picture(found, where, name)
        uv = (float(t.get("uv_width") or whole[0]), float(t.get("uv_height") or whole[1])) if form == "free" else whole
        frame = round(picture.shape[1] * uv[1] / uv[0])
        if frame and picture.shape[0] >= 2 * frame and picture.shape[0] % frame == 0:
            told("a texture moves; the model has its first picture", "let a light or an effect move instead: clip.light, fx.attached", name)
            picture = picture[:frame]
        sheets.all.append((name, picture, uv, t.get("render_mode") in ("emissive", "additive")))
    ids = {t.get("uuid"): i for i, t in enumerate(data.get("textures") or [])}
    _choose(sheets, texture, whole, where)
    shift = 8.0 if form in ("java_block",) else 0.0            # its blocks go from 0 to 16

    def place(v):
        return (-(v[0] - shift) + 0.0, v[1], v[2] - shift)
    elements, groups = {e["uuid"]: e for e in data.get("elements") or [] if "uuid" in e}, {g["uuid"]: g for g in data.get("groups") or [] if "uuid" in g}
    used: set = set()
    names: dict = {}
    if not data.get("elements"):
        raise McfaError(where, "there are no boxes in it", "a model is made of cubes")

    def cube(bone, e):
        kind = e.get("type", "cube")
        if e.get("export") is False or e.get("visibility") is False:              # guides: a hitbox, a shadow of its own, a body to work around
            return
        label = str(e.get("name", kind))
        if kind == "locator":
            bone.locator(_clean(label, spots), place(_three(e.get("position", e.get("from")))))
        elif kind == "null_object":
            told("inverse kinematics is not read", "bake it in Blockbench first (\"Bake Inverse Kinematics\"), or use arms.reach and gait.stand", label)
        elif kind in NOT_BOXES:
            told(f"{NOT_BOXES[kind]} cannot come along: Minecraft draws creatures with boxes on Bedrock", "make that part of cubes in Blockbench, or in Python on the same bone", label)
        elif kind == "cube":
            low, high = _three(e["from"]), _three(e["to"])
            size = tuple(b - a for a, b in zip(low, high))
            inflate, stretch = float(e.get("inflate") or 0), _three(e.get("stretch"), (1, 1, 1))
            turn, origin = _three(e.get("rotation")), _three(e.get("origin"))
            mirror = bool(e.get("mirror_uv")) or version < (4, 5) and bool(meta.get("box_uv")) and e.get("shade") is False
            rects = _box_uv(e.get("uv_offset") or (0, 0), size, mirror) if e.get("box_uv", meta.get("box_uv")) else None
            light = max(0, min(15, float(e.get("light_emission") or 0))) / 15
            faces = {}
            for f in FACES:
                face = (e.get("faces") or {}).get(f, {} if rects else None)
                if face is None or face.get("enabled") is False or "texture" in face and face["texture"] is None:
                    continue
                rect = rects[f] if rects else face.get("uv") or (0, 0, 0, 0)
                if not rects and f in ("up", "down"):
                    rect = (rect[2], rect[3], rect[0], rect[1])
                which = face.get("texture", 0)
                which = ids.get(which, 0) if isinstance(which, str) else int(which or 0)
                if rect[0] != rect[2] and rect[1] != rect[3]:
                    faces[f] = sheets.art(which, rect, int(face.get("rotation") or 0) // 90, light)
            if stretch != (1.0, 1.0, 1.0):
                middle, half = [(a + b) / 2 for a, b in zip(low, high)], [(s / 2 + inflate) * k for s, k in zip(size, stretch)]
                low, high, inflate = [m - h for m, h in zip(middle, half)], [m + h for m, h in zip(middle, half)], 0.0
                low, high = [min(p) for p in zip(low, high)], [max(p) for p in zip(low, high)]              # stretched below 0 it lies the other way around, in the same place
                size = tuple(b - a for a, b in zip(low, high))
            corner = place((high[0], low[1], low[2]))
            turned = (-turn[0] + 0.0, -turn[1] + 0.0, turn[2]) if any(turn) else None
            if faces:
                bone.cubes.append(Box(tuple(round(v, 4) + 0.0 for v in corner), tuple(round(abs(s), 4) for s in size), faces, inflate, turned, place(origin) if turned else None))
        elif kind != "bounding_box":
            told("parts of a kind that is not known", "make them of cubes", f"{label} ({kind})")
    spots: set = set()
    rest: list = []

    def walk(children, parent):
        for child in children:
            if isinstance(child, str) or "children" not in child:
                key = child if isinstance(child, str) else child.get("uuid")
                if key in elements:
                    if parent is None:
                        rest.append(elements[key])
                    else:
                        cube(parent, elements[key])
                continue
            g = {**child, **groups.get(child.get("uuid"), {})}
            if g.get("export") is False or g.get("visibility") is False:
                continue
            turn = _three(g.get("rotation"))
            name = _clean(g.get("name", "bone"), used)
            made = model.bone(name, tuple(round(v, 4) for v in place(_three(g.get("origin"), (shift, 0, shift)))), (-turn[0] + 0.0, -turn[1] + 0.0, turn[2] * (-1 if version < (3, 2) else 1) + 0.0), parent)
            names[g.get("uuid")] = name
            names.setdefault(str(g.get("name")).lower(), name)
            walk(child["children"], made)
    walk(data.get("outliner") or list(elements), None)
    if rest:                                           # boxes that hang on nothing
        bone = model.bone(_clean("root", used))
        for e in rest:
            cube(bone, e)
    named = _placeholders(data.get("animation_variable_placeholders") or data.get("variable_placeholders"))
    called = _clip_names([a.get("name", "clip") for a in data.get("animations") or []])
    way = (1, 1, 1) if version < (5, 0) else None      # until 5.0 clips were written as in the files of Bedrock
    for a in data.get("animations") or []:
        tracks: dict = {}
        for key, animator in (a.get("animators") or {}).items():
            what, kind = f"{called[a['name']]}, {animator.get('name', key)}", animator.get("type", "bone")
            if key == "effects" or kind == "effect":
                for k in animator.get("keyframes") or []:
                    _moment(told, called[a["name"]], k.get("channel"), k.get("time"), [p.get("effect") or p.get("script") for p in k.get("data_points") or []])
                continue
            if kind != "bone":
                if animator.get("keyframes"):
                    told("clips move something that is no bone", "move a bone instead", animator.get("name", key))
                continue
            if animator.get("rotation_global"):
                told("bones that keep their direction whatever the body does turn along here", "leave the turn of the body out of them with clip.add", animator.get("name", key))
            bone = key if key in names else str(animator.get("name")).lower()
            for k in animator.get("keyframes") or []:
                channel = k.get("channel")
                if channel not in ("rotation", "position", "scale") or not k.get("data_points"):
                    continue
                signs = way or {"rotation": (-1, -1, 1), "position": (-1, 1, 1), "scale": (1, 1, 1)}[channel]
                turned = [tuple(v * s for v, s in zip(_three(k.get(f"bezier_{side}_value")), signs)) for side in ("left", "right")]
                handles = (_three(k.get("bezier_left_time"), (-0.1,) * 3), turned[0]), (_three(k.get("bezier_right_time"), (0.1,) * 3), turned[1])
                points = [[p.get("x", 0), p.get("y", p.get("x", 0)), p.get("z", p.get("x", 0))] for p in k["data_points"]]
                tracks.setdefault((bone, channel), []).append(_key(k.get("time", 0), points, k.get("interpolation"), told, what, signs, handles, named))
        for option in ("anim_time_update", "blend_weight", "start_delay", "loop_delay"):
            if a.get(option):
                told(f"{option} of clips is not used", "set the speed of a clip with model.find_clip(name).set(speed=...)", called[a["name"]])
        _clip(model, called[a["name"]], a.get("length", 0), {"loop": True, "hold": "hold"}.get(a.get("loop"), False), tracks, names, told)
    if data.get("animation_controllers"):
        told("animation controllers are not read", "mod.entity(...) says which clip belongs to standing, walking and dying, and behavior plays the others", "")
    return names


def _moment(told: Told, clip: str, channel, time, names):
    for n in names:
        if channel == "timeline":
            told("instructions in clips are not used", "name the moment with model.find_clip(name).mark(\"hit\", seconds), and let behavior do it", clip)
        elif n:
            told(f"{'sounds' if channel == 'sound' else 'particles'} in clips have only a name", f"add them: model.find_clip(name).{'sound(...)' if channel == 'sound' else 'effect(...)'}", f"{n} in {clip} at {float(time or 0):g}s")


def _choose(sheets: Sheets, texture, uv, where: str):
    """texture: a picture from a file, or the name of one that is in the project."""
    if texture is None:
        if not sheets.all:
            raise McfaError(where, "it has no texture", 'paint one in Blockbench, or give texture="models/fox.png"')
        return
    known = [re.sub(r"\.png$", "", n) for n, *_ in sheets.all]
    if str(texture).removesuffix(".png") in known:
        sheets.one = known.index(str(texture).removesuffix(".png"))
        return
    from ..project import own_file
    if not own_file(texture).is_file():
        raise McfaError(where, f"texture {str(texture)!r} does not exist", f"give the path of a .png{', or one that is in the project: ' + ', '.join(known) if known else ''}")
    sheets.all.append((Path(texture).name, _picture(own_file(texture), where, str(texture)), uv, False))
    sheets.one = len(sheets.all) - 1


def _geometry(model, data: dict, sheets: Sheets, told: Told, path: Path, where: str, texture) -> dict:
    """A geometry of Bedrock, also from before 1.12."""
    from .builder import Box
    if "minecraft:geometry" in data:
        all_ = [(g.get("description", {}).get("identifier", ""), g) for g in data["minecraft:geometry"]]
    else:
        all_ = [(k, v) for k, v in data.items() if k.startswith("geometry.") and isinstance(v, dict)]
    if not all_:
        raise McfaError(where, f"{path.name} is not a model that can be read", "use a project of Blockbench (.bbmodel), or Bedrock geometry (.geo.json); in Blockbench, open it and save it as a project")
    if len(all_) > 1:
        told("there are more models in this file, and only the first is used", "put each in a file of its own", ", ".join(n for n, _ in all_[1:]))
    shape = all_[0][1]
    about = shape.get("description", shape)
    uv = tuple(float(about.get(f"texture_{k}", about.get(f"texture{k}", 16))) for k in ("width", "height"))
    texture = texture or next((p for p in (path.with_name(path.name.split(".")[0] + ".png"),) if p.is_file()), None)
    if texture is None:
        raise McfaError(where, "Bedrock geometry has no texture in it", f'give one: texture="models/{path.name.split(".")[0]}.png", or put it beside the file under that name')
    _choose(sheets, texture, uv, where)
    used: set = set()
    names, spots, waiting = {}, set(), list(shape.get("bones") or [])
    if not any(b.get("cubes") for b in waiting):
        raise McfaError(where, "there are no boxes in it", "a model is made of cubes")
    known = {str(b.get("name")).lower() for b in waiting}
    while waiting:                                     # a bone may stand before what it hangs on
        ready = [b for b in waiting if not b.get("parent") or str(b["parent"]).lower() in names or str(b["parent"]).lower() not in known]
        if not ready:
            raise McfaError(where, f"bones hang on each other in a circle: {', '.join(str(b.get('name')) for b in waiting)}", "give one of them another parent")
        b = ready[0]
        waiting.remove(b)
        name = _clean(b.get("name", "bone"), used)
        names[str(b.get("name")).lower()] = name
        parent = model.find(names[str(b["parent"]).lower()]) if b.get("parent") and str(b["parent"]).lower() in names else None
        bone = model.bone(name, _three(b.get("pivot")), _three(b.get("rotation", b.get("bind_pose_rotation"))), parent)
        for c in b.get("cubes") or []:
            origin, size, faces = _three(c.get("origin")), _three(c.get("size")), {}
            around = c.get("uv", (0, 0))
            rects = _box_uv(around, size, bool(c.get("mirror", b.get("mirror", False)))) if isinstance(around, (list, tuple)) else {}
            for f in FACES:
                face = {} if rects else around.get(f)
                if face is None:
                    continue
                w, h = {"north": (0, 1), "south": (0, 1), "east": (2, 1), "west": (2, 1), "up": (0, 2), "down": (0, 2)}[f]
                wide, high = (face.get("uv_size") or (size[w], size[h])) if not rects else (0, 0)
                rect = rects[f] if rects else (face["uv"][0], face["uv"][1], face["uv"][0] + wide, face["uv"][1] + high)
                if rect[0] != rect[2] and rect[1] != rect[3]:
                    faces[f] = sheets.art(0, rect, int(face.get("uv_rotation") or 0) // 90, 0.0)
            turned = _three(c["rotation"]) if any(c.get("rotation") or ()) else None
            middle = tuple(o + s / 2 for o, s in zip(origin, size))
            if faces:
                bone.cubes.append(Box(origin, size, faces, float(c.get("inflate", b.get("inflate", 0)) or 0), turned, _three(c.get("pivot"), middle) if turned else None))
        for n, at in (b.get("locators") or {}).items():
            bone.locator(_clean(n, spots), _three(at.get("offset") if isinstance(at, dict) else at))
        for what, said in (("poly_mesh", "meshes"), ("texture_meshes", "texture meshes")):
            if b.get(what):
                told(f"{said} cannot come along: Minecraft draws creatures with boxes on Bedrock", "make that part of cubes in Blockbench, or in Python on the same bone", name)
    return names


def _bedrock_clips(model, data: dict, names: dict, told: Told):
    all_ = data.get("animations") or {}
    called = _clip_names(list(all_))
    for whole, a in all_.items():
        tracks: dict = {}
        for bone, channels in (a.get("bones") or {}).items():
            for channel, keys in channels.items():
                if channel not in ("rotation", "position", "scale"):
                    continue
                what = f"{called[whole]}, {bone}"

                def three(v):
                    v = v.get("vector", v) if isinstance(v, dict) else v             # GeckoLib writes {"vector": [...], "easing": ...}
                    return list(v) if isinstance(v, (list, tuple)) else [v] * 3
                if not isinstance(keys, dict) or "vector" in keys or "post" in keys or "pre" in keys:
                    keys = {"0": keys}
                out = []
                for t, v in sorted(keys.items(), key=lambda kv: float(kv[0])):
                    way, points = None, [v]
                    if isinstance(v, dict):
                        way = v.get("lerp_mode")
                        if v.get("easing") not in (None, "linear"):
                            told("easings of GeckoLib become straight lines", "save the project itself (.bbmodel) with bezier or smooth keyframes, or set keys in Python", str(v["easing"]))
                        if "pre" in v or "post" in v:
                            points = [v.get("pre", v.get("post")), v.get("post", v.get("pre"))]
                    out.append(_key(float(t), [three(p) for p in points], way, told, what))
                tracks[bone.lower(), channel] = out
        for channel, key in (("sound", "sound_effects"), ("particle", "particle_effects"), ("timeline", "timeline")):
            for t, v in (a.get(key) or {}).items():
                _moment(told, called[whole], channel, t, [x.get("effect") if isinstance(x, dict) else x for x in (v if isinstance(v, list) else [v])])
        loop = a.get("loop", False)
        _clip(model, called[whole], a.get("animation_length", 0), "hold" if loop == "hold_on_last_frame" else bool(loop), tracks, names, told)


def leave_out(model, names) -> None:
    """Take bones away, with everything on them and what clips do with them."""
    from .builder import _below
    gone = {b for n in names for top in [model.find(n)] for b in model._bones if _below(b, top)}
    model._bones = [b for b in model._bones if b not in gone]
    for c in model._clips:
        for b in gone:
            c._tracks.pop(b.name, None)


def read(model, path, texture=None, glow=None, animations=None) -> list[tuple[str, str]]:
    """Fill a new Model. Gives what could not come along."""
    from ..project import own_file
    path, where, told = own_file(path), f"model {str(path)}", Told()
    data = _json(path, where)
    sheets = Sheets(told)
    if glow is not None:
        if not own_file(glow).is_file():
            raise McfaError(where, f"glow {str(glow)!r} does not exist", "give the path of a .png as large as the texture, with only the pixels that give light")
        sheets.glow = _picture(own_file(glow), where, str(glow))
    try:
        if "meta" in data and ("elements" in data or "outliner" in data or "cubes" in data):
            names = _project(model, data, sheets, told, path, where, texture)
        else:
            names = _geometry(model, data, sheets, told, path, where, texture)
        beside = path.with_name(path.name.split(".")[0] + ".animation.json")
        files = [animations] if isinstance(animations, (str, Path)) else list(animations) if animations is not None else [beside] if beside.is_file() and path.suffix == ".json" else []
        for f in files:
            _bedrock_clips(model, _json(own_file(f), where), names, told)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
        raise McfaError(where, f"something in it is not as expected: {type(e).__name__} {e}", "open it in Blockbench, look for what it complains about, and save it again") from e
    wide = max(n * p.shape[1] / u[0] / n for n, p, u in ((1, s[1], s[2]) for s in sheets.all))
    model.density = max(0.25, min(8.0, round(wide * 4) / 4))
    return told.lines()


def pace(model, clip, feet) -> float:
    """Blocks per second at which the feet stand still while they are on the ground, or 0 when it is no walk."""
    from .pose import Surface
    surface = Surface(model)
    times = np.linspace(0, clip.length, max(8, math.ceil(clip.length * 40)) + 1)
    points = surface.path(clip, times)
    step, found = times[1] - times[0], []
    index = {b.name: i for i, b in enumerate(model.bones)}
    for name in feet:
        mine = points[:, surface.bone == index[name]]
        if not mine.size:
            continue
        lowest = mine[..., 1].min(axis=(1, 2))
        if lowest.min() > 2 or np.ptp(mine[..., 2].mean(axis=(1, 2))) < 0.5:
            continue
        for i in range(len(times) - 1):
            if max(lowest[i], lowest[i + 1]) < lowest.min() + 0.4:
                under = mine[i, ..., 1] < lowest[i] + 0.3
                found.append(float((mine[i + 1, ..., 2] - mine[i, ..., 2])[under].mean() / step))
    back = [v for v in found if v > 0]                 # a leg that swings without lifting goes forward over the ground too
    speed = float(np.median(back)) / 16 if len(back) > 0.2 * len(found) else 0.0
    return round(speed, 2) if speed > 0.15 else 0.0
