"""A structure from two sides, with every block in the color that it has, about. The real blocks are only in the game: `mcfa lab`."""
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image

from ..model import ir, mat
from ..model.builder import Model
from ..structure import state
from .effects import TICK, Swarm, draw
from .make import CORNERS, Shot, _save
from .render import fit, layers, sheet
from .sources import grounded, sources, standing

SHADED = 1500                                                            # boxes: of more, nobody sees the shadow in the corners, and working it out takes minutes
AFTER, MOST_SOURCES = 4.0, 24                                            # seconds that effects have gone on, and how many are drawn
LOOSE = [((0.25, 0, 0.25), (0.75, 0.6, 0.75))]                             # a flower or anything else that nobody walks into
BLOCK = 4                                                                # pixels of the model for one block
COLORS = [("cherry_leaves", "#eeb0cc"), ("petals", "#f2a6c8"), ("wildflowers", "#e6d26a"), ("leaf_litter", "#8a5a30"), ("podzol", "#6b4a24"), ("deepslate", "#4a4a4f"), ("blackstone", "#2c2730"), ("nether_brick", "#2f181c"), ("mossy", "#707766"), ("sandstone", "#d9cd9c"), ("sand", "#dbd0a3"), ("terracotta", "#9a5f45"), ("quartz", "#ebe5dd"),
          ("prismarine", "#639c8f"), ("end_stone", "#dde0a5"), ("purpur", "#a97ba9"), ("obsidian", "#150f22"), ("copper", "#c06c50"), ("gold", "#f6d03c"), ("iron", "#d8d8d8"), ("diamond", "#62ebe3"),
          ("emerald", "#2bcb58"), ("amethyst", "#8662bf"), ("glowstone", "#f3c971"), ("lantern", "#f0b050"), ("torch", "#ffd070"), ("campfire", "#e08830"), ("lava", "#e0621a"), ("magma", "#a04516"),
          ("water", "#3f63d8"), ("ice", "#9cbffb"), ("snow", "#f4fafa"), ("glass", "#c3dce4"), ("grass", "#6f9a4a"), ("moss", "#5a6f2d"), ("leaves", "#4d7a2c"), ("vine", "#4d7a2c"), ("dirt", "#866043"),
          ("path", "#94793f"), ("mud", "#6a5a4d"), ("gravel", "#837f7e"), ("andesite", "#888989"), ("diorite", "#bdbdbf"), ("granite", "#956756"), ("tuff", "#6d6e67"), ("calcite", "#dfe0dc"), ("bricks", "#7a7a7a"),
          ("stone", "#7f7f7f"), ("dark_oak", "#43301a"), ("spruce", "#735531"), ("birch", "#c1af79"), ("jungle", "#a07351"), ("acacia", "#a85a32"), ("mangrove", "#75362f"), ("cherry", "#e2b3ac"),
          ("bamboo", "#c1ad50"), ("pale_oak", "#e3d9d8"), ("crimson", "#653147"), ("warped", "#2b6963"), ("oak", "#a2834f"), ("hay", "#a68b0d"), ("bookshelf", "#a2834f"), ("chest", "#a4702c"), ("barrel", "#87643a"),
          ("cobweb", "#e4e9ea"), ("bone", "#e2dec6"), ("wool", "#e9ecec")]
DYES = {"white": "#e9ecec", "orange": "#e07818", "magenta": "#bd44b3", "light_blue": "#3aafd9", "yellow": "#f8c527", "lime": "#70b919", "pink": "#ed8dac", "gray": "#3e4447", "light_gray": "#8e8e86",
        "cyan": "#158991", "purple": "#792aac", "blue": "#35399d", "brown": "#724728", "green": "#546d1b", "red": "#a12722", "black": "#141519"}


def color(name: str) -> str:
    short = name.partition(":")[2]
    for dye in sorted(DYES, key=len, reverse=True):
        if short.startswith(dye + "_") and short[len(dye) + 1:].split("_")[0] in ("wool", "carpet", "concrete", "terracotta", "stained", "glazed", "banner", "bed", "shulker", "candle"):
            return DYES[dye]
    if short == "bricks" or short.startswith("brick_"):
        return "#96614f"
    return next((c for word, c in COLORS if word in short), "#9a8f86")


def _shape(name: str, own: dict) -> "list | None":
    """The boxes of a block that is not a whole one, as (from, to) in shares of a block; None for a whole one."""
    end = name.partition(":")[2]
    if end.endswith("_slab"):
        return None if own.get("type") == "double" else [((0, 0.5, 0), (1, 1, 1)) if own.get("type") == "top" else ((0, 0, 0), (1, 0.5, 1))]
    if end.endswith("_stairs"):
        low, high = ((0, 0, 0), (1, 0.5, 1)), {"north": ((0, 0.5, 0), (1, 1, 0.5)), "south": ((0, 0.5, 0.5), (1, 1, 1)), "west": ((0, 0.5, 0), (0.5, 1, 1)), "east": ((0.5, 0.5, 0), (1, 1, 1))}[own.get("facing", "north")]
        return [low, high] if own.get("half") != "top" else \
            [((0, 0.5, 0), (1, 1, 1)), tuple((x, y - 0.5, z) for x, y, z in high)]
    if end.endswith(("carpet", "pressure_plate", "rail", "petals", "wildflowers", "leaf_litter")) or end == "snow":
        return [((0, 0, 0), (1, 0.12, 1))]
    if "vines" in end or end == "hanging_roots":
        return [((0.3, 0, 0.3), (0.7, 1, 0.7))]
    if end.endswith(("fence", "_wall", "iron_bars", "chain", "pane")):
        return [((0.25, 0, 0.25), (0.75, 1, 0.75))]
    if any(w in end for w in ("torch", "lantern", "candle", "wheat", "carrots", "potatoes", "beetroots", "flower", "sapling", "button", "lever", "pot", "rod")):
        return [((0.25, 0, 0.25), (0.75, 0.5, 0.75))]
    if end.endswith(("_door", "ladder", "trapdoor", "vine", "banner", "sign")):
        return [{"north": ((0, 0, 0.75), (1, 1, 1)), "south": ((0, 0, 0), (1, 1, 0.25)), "west": ((0.75, 0, 0), (1, 1, 1)), "east": ((0, 0, 0), (0.25, 1, 1))}[own.get("facing", "north")]]
    return None


def _boxes(plan, own: dict, loose=()) -> dict[str, list]:
    """Color -> boxes in blocks. loose: which of the own ones are not a whole block, such as a flower. What nobody can see is left out, and equal blocks in a row become one box."""
    out, whole = {}, {}
    for p, block in plan.blocks.items():
        name, given = state(block)
        short = name.partition(":")[2]
        if name in ("minecraft:air", "minecraft:cave_air", "minecraft:structure_void"):
            continue
        c = own.get(short) or color(name)
        parts = _shape(name, given) if short not in own else LOOSE if short in loose else None
        if parts is None:
            whole[p] = c
        else:
            out.setdefault(c, []).extend((tuple(a + v for a, v in zip(p, lo)), tuple(a + v for a, v in zip(p, hi))) for lo, hi in parts)
    seen = {p: c for p, c in whole.items() if any((p[0] + x, p[1] + y, p[2] + z) not in whole for x, y, z in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)))}
    for start in sorted(seen, key=lambda p: (p[1], p[2], p[0])):
        if start not in seen:
            continue
        c, end = seen[start], list(start)
        for axis in (0, 2, 1):                                           # grow to the east, then to the south, then up, as long as all of it is the same
            while True:
                more = [(x, y, z) for x in range(start[0], end[0] + 1) for y in range(start[1], end[1] + 1) for z in range(start[2], end[2] + 1)]
                side = [tuple(end[axis] + 1 if i == axis else v for i, v in enumerate(p)) for p in more if p[axis] == end[axis]]
                if not all(seen.get(p) == c for p in side):
                    break
                end[axis] += 1
        for p in [(x, y, z) for x in range(start[0], end[0] + 1) for y in range(start[1], end[1] + 1) for z in range(start[2], end[2] + 1)]:
            del seen[p]
        out.setdefault(c, []).append((start, tuple(v + 1 for v in end)))
    return out


def _middle(texture) -> str:
    """The color of a block of the mod itself, from a distance."""
    return "#" + "".join(f"{round(v):02x}" for v in texture[texture[..., 3] > 0][:, :3].mean(0))


def _map(plan, own: dict, cut: "int | None" = None) -> Image.Image:
    """From above, a few pixels for each block: higher is lighter. cut: without everything above that height, to look into rooms."""
    top = {}
    for (x, y, z), block in plan.blocks.items():
        if (cut is None or y <= cut) and (y > top.get((x, z), (-999, ""))[0]) and state(block)[0] not in ("minecraft:air", "minecraft:cave_air", "minecraft:structure_void"):
            top[x, z] = (y, block)
    (x0, y0, z0), (x1, y1, z1) = plan._bounds()
    picture = np.zeros((z1 - z0 + 1, x1 - x0 + 1, 3), np.uint8) + np.uint8((40, 44, 52))
    for (x, z), (y, block) in top.items():
        name = state(block)[0]
        c = (own.get(name.partition(":")[2]) or color(name)).lstrip("#")
        light = 0.55 + 0.45 * (y - y0) / max(1, (y1 if cut is None else cut) - y0)
        picture[z - z0, x - x0] = [min(255, int(int(c[i:i + 2], 16) * light)) for i in (0, 2, 4)]
    scale = max(1, 460 // max(picture.shape[:2]))
    out = Image.new("RGB", (480, 480), (28, 30, 36))
    big = Image.fromarray(picture).resize((picture.shape[1] * scale, picture.shape[0] * scale), Image.NEAREST)
    out.paste(big, ((480 - big.width) // 2, (480 - big.height) // 2))
    return out


def _through(plan, own: dict, axis: int) -> Image.Image:
    """What somebody sees who cuts it through the middle: the ground around it, and what it takes away from that. axis: 0 looks to the north, 2 to the west."""
    low, high = plan._bounds()
    middle, side, edge = (low[2 - axis] + high[2 - axis]) // 2, high[axis] - low[axis] + 1, 3
    tall = max(high[1], 2) - low[1] + 1 + edge
    picture = np.zeros((tall, side + 2 * edge, 3), np.uint8) + np.uint8((150, 190, 235))
    top = max(high[1], 2)
    picture[top:] = (121, 85, 58)                                            # y=0 is the uppermost block of the ground
    picture[top] = (111, 154, 74)
    for p, block in plan.blocks.items():
        name = state(block)[0]
        if p[2 - axis] != middle or name == "minecraft:structure_void":
            continue
        x = (p[axis] - low[axis] if axis == 0 else high[axis] - p[axis]) + edge
        c = (own.get(name.partition(":")[2]) or color(name)).lstrip("#")
        empty = name in ("minecraft:air", "minecraft:cave_air")
        picture[top - p[1], x] = (196, 218, 240) if empty and p[1] <= 0 else picture[top - p[1], x] if empty else [int(c[i:i + 2], 16) for i in (0, 2, 4)]
    scale = max(1, 460 // max(picture.shape[:2]))
    out = Image.new("RGB", (480, 480), (28, 30, 36))
    big = Image.fromarray(picture).resize((picture.shape[1] * scale, picture.shape[0] * scale), Image.NEAREST)
    out.paste(big, ((480 - big.width) // 2, (480 - big.height) // 2))
    return out


def _with_effects(mod, model, view, there, middle) -> Image.Image:
    """The blocks, and what goes on there by itself as it is after a few seconds. Each effect is worked out once for every way that it goes."""
    camera, swarms = fit(model, *view, [(None, 0.0)]), {}
    image, near = layers(model, camera, (960, 960), ground=True)
    small = BLOCK / 16
    for x in there:
        key = x.effect, tuple(round(v, 3) for v in x.way), x.rises
        if key not in swarms:
            swarms[key] = swarm = Swarm(standing(mod.effects[x.effect], x.rises), (-x.way[0], x.way[1], -x.way[2]), scale=small, floor=None)
            loop = swarm.effect.length
            for n in range(1, round(AFTER / TICK) + 1):
                swarm.step()
                if n % max(1, round(loop / TICK)) == 0:                      # it begins again, as in the game
                    swarm.fired = [False] * len(swarm.fired)
                    swarm.effect = replace(swarm.effect, emitters=[replace(e, start=e.start + loop) for e in swarm.effect.emitters])
        spot = tuple((p - m0) * small * way for p, m0, way in zip(x.at, middle, (-1, 1, -1)))
        image = np.array(draw(swarms[key], camera, (960, 960), origin=spot, under=(image, near)), np.float32)
    return Image.fromarray(image.clip(0, 255).astype(np.uint8), "RGB").resize((480, 480), Image.Resampling.BOX)


def preview_structure(mod, name: str, root: Path) -> Path:
    images, labels, s = [], [], mod.structures[name]
    own, loose = {n: _middle(b.looks[0].texture) for n, b in mod.blocks.items()}, {n for n, b in mod.blocks.items() if not b.solid}
    shown = [(f"{name} {i + 1}" if len(s.plans) > 1 else name, p) for i, (p, _) in enumerate(s.plans[:4])]
    if s.rooms:                                                              # first two that the game could make of them, then the rooms
        from .rooms import assemble
        for seed in (1, 2):
            whole, there = assemble(s, seed)
            start = whole._bounds()
            doors = [at[1] for p, _ in s.plans for at in p.doors]
            images += [_map(whole, own), _map(whole, own, min(doors, default=0) + 1)]
            size = " x ".join(str(b - a + 1) for a, b in zip(*start))
            labels += [f"{name}, for example, with {len(there)} rooms, from above: {size}", "the same, cut open at its first doors"]
        shown += [(f"{n} {i + 1}" if len(all_) > 1 else n, p) for n, all_ in s.rooms.items() for i, (p, _) in enumerate(all_)][:12]
    for i, (what, plan) in enumerate(shown):
        low, high = plan._bounds()
        parts = sorted(_boxes(plan, own, loose).items())
        large = sum(len(boxes) for _, boxes in parts) > SHADED
        m = Model(f"plan_{i}", shade=0 if large else 1)
        m._grid = large
        bone = m.bone("blocks")
        middle = ((low[0] + high[0] + 1) / 2, 1, (low[2] + high[2] + 1) / 2)       # y=0 is in the ground
        for c, boxes in parts:
            made = mat.color(c)
            for a, b in boxes:
                size = tuple((q - p) * BLOCK for p, q in zip(a, b))
                x, y, z = (((p + q) / 2 - m0) * BLOCK for p, q, m0 in zip(a, b, middle))
                bone.box(size, made, center=(-x, y, z))                      # the space of a model is a mirror of that of the world
        w, h, d = plan.size()
        e = ir.Entity(name, m.bake(), max(w, d) * BLOCK / 16, h * BLOCK / 16, None, 0, None, [])
        there = [x if not x.ground else on and replace(x, at=on) for x in sources(mod, plan) for on in [x.ground and grounded(plan, x.at)]]
        for k in (0, 1):
            images.append(_with_effects(mod, e.model, CORNERS[k], [x for x in there if x][:MOST_SOURCES], middle) if any(there) else Shot().draw(e, *CORNERS[k], 480))
            labels.append(f"{what}, {('front', 'back')[k]}: {w} x {h} x {d}, {len(plan.blocks)} blocks" + (f", {len(there)} effect{'s' * (len(there) != 1)}" if there else ""))
        if low[1] < 0:                                                       # the ground of the pictures hides all that is below it
            images += [_through(plan, own, 0), _through(plan, own, 2)]
            labels += [f"{what}, cut through the middle, to the north: {-low[1]} deep", "the same, to the west"]
    out = root / ".mcfa" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    return _save(sheet(images, labels, 2), out / f"structure_{name}.png")
