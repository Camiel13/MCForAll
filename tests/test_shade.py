"""Light and shadow in the texture, and the materials that it falls on."""
import numpy as np
import pytest

from mcforall import McfaError, Model, mat
from mcforall.model.ir import Detail
from mcforall.model.paint import Patch

FLAT = mat.color("#808080", grain=0, shade=0, edge=0)
GREY = mat.color("#808080", grain=0.02, shade=0, edge=0)       # no two faces are quite equal, so each has light of its own


def model(shade=1.0, detail=Detail.STANDARD):
    return Model("m", detail, shade=shade)


def art(baked, bone, face, cube=0, layer=None):
    """The texels of a face the way it is seen, brightness only."""
    u, v, w, h = baked.bone(bone).cubes[cube].uv[face]
    sheet = baked.texture if layer is None else layer
    cut = sheet[v:v + h, min(u, u + w):max(u, u + w)].astype(float)
    return (cut[:, ::-1] if w < 0 else cut)[..., :3].mean(-1)


def test_a_corner_is_dark_and_open_ground_is_not():
    m = model()
    m.bone("b").box((40, 2, 40), GREY, center=(0, 1, 0)).box((40, 12, 2), GREY, center=(0, 8, 19))
    floor = art(m.bake(), "b", "up")[::-1]             # rows now run from the front (-Z) to the back
    middle = floor[:, 40]
    wall = int((18 + 20) * 2)
    assert middle[wall - 1] < 0.72 * middle[40] and middle[wall - 1] < middle[wall - 4] < middle[wall - 9]
    assert np.ptp(middle[10:50]) < 7


def test_shade_does_not_change_places_alpha_or_light():
    def build(shade):
        m = model(shade)
        b = m.bone("b", (0, 10, 0))
        b.box((8, 6, 8), mat.scales("#507040"), center=(0, 10, 0)).box((4, 4, 4), mat.glow(FLAT, 3), center=(0, 14, 0))
        b.box((12, 0, 6), {"up": mat.cut(mat.membrane("#a06040"), lambda p: p.x > p.z)}, center=(8, 11, 0))
        leg = m.bone("left_leg", (3, 8, 0), parent=b).box((3, 8, 3), FLAT, center=(3, 4, 0))
        m.mirror(leg)
        return m.bake()
    off, on, strong = build(0), build(1), build(2)
    for other in (on, strong):
        assert off.texture.shape == other.texture.shape and (off.texture[..., 3] == other.texture[..., 3]).all()
        assert np.ptp([(x.glow > 0).sum() for x in (off, other)]) == 0
    # What gives light keeps its own color
    bright = on.glow.max(-1) > 250
    assert bright.any() and (on.texture[bright] == off.texture[bright]).all() and (on.glow == off.glow).all()
    assert np.abs(strong.texture.astype(int) - off.texture).sum() > np.abs(on.texture.astype(int) - off.texture).sum() > 0
    again = build(1)
    assert (again.texture == on.texture).all()


def test_equal_faces_still_share_their_texture():
    def sheet(shade, **more):
        m = model(shade)
        b = m.bone("b")
        b.box((30, 2, 30), FLAT, center=(0, 1, 0))
        for k in range(6):                             # one of them stands against a wall
            b.box((2, 6, 2), mat.stone(), center=(5 * k - 12, 5, 0), **more)
        b.box((2, 10, 8), FLAT, center=(15, 7, 0))
        return m.bake()
    assert sheet(1, share="post").texture.shape == sheet(0, share="post").texture.shape
    baked = sheet(1, share="post")
    assert len({baked.bone("b").cubes[k].uv["north"] for k in range(1, 7)}) == 1


def test_plain_faces_get_light_of_their_own_when_there_is_room():
    m = model()
    b = m.bone("b").box((40, 2, 40), mat.stone(), center=(0, 1, 0))             # takes 256x128, with much left over
    b.box((4, 4, 4), FLAT, center=(-10, 4, 0)).box((4, 4, 4), FLAT, center=(10, 4, 0)).box((6, 20, 20), mat.stone(), center=(15.5, 12, 0))
    on = m.bake()
    m.shade = 0
    assert on.texture.shape == m.bake().texture.shape
    assert art(on, "b", "west", 2).mean() < 0.95 * art(on, "b", "west", 1).mean()                # one of them looks at a wall


def test_both_sides_of_a_skin_stay_the_same():
    m = model()
    b = m.bone("b").box((6, 6, 6), FLAT, center=(0, 0, 0))
    b.box((14, 0, 10), {"up": mat.membrane("#a06040"), "down": mat.membrane("#a06040")}, center=(10, 1, 0))
    baked = m.bake()
    up, down = art(baked, "b", "up", 1), art(baked, "b", "down", 1)
    assert min(np.abs(up - down).max(), np.abs(up - down[::-1]).max()) < 1
    assert up[:, 1].mean() < up[:, -4].mean()          # near the box it is darker


def test_the_top_edge_is_light_only_where_the_shape_ends():
    m = model()
    m.bone("b").box((10, 10, 10), GREY, center=(0, 5, 0))
    side = art(m.bake(), "b", "north")
    assert side[0, 5] > 1.15 * side[2, 5] and side[-1, 5] < side[2, 5]
    m = model()                                        # the same block, cut in two halves that go on in each other
    m.bone("b").box((10, 5, 10), GREY, center=(0, 2.5, 0)).box((9.9, 5, 9.9), GREY, center=(0, 7.5, 0))
    lower = art(m.bake(), "b", "north")
    assert lower[0, 5] <= 1.09 * lower[2, 5]


def test_a_part_goes_from_light_to_dark_as_a_whole():
    m = model()
    body = m.bone("body", (0, 24, 0)).box((10, 8, 16), GREY, center=(0, 24, 0))
    upper = body.bone("left_upper", (8, 20, 0)).box((4, 10, 4), GREY, center=(8, 15, 0))
    upper.bone("left_lower", (8, 10, 0)).box((4, 10, 4), GREY, center=(8, 5, 0))
    baked = m.bake()
    top, bottom = art(baked, "left_upper", "west"), art(baked, "left_lower", "west")
    assert top[8:12].mean() > bottom[8:12].mean() > bottom[-3:].mean()
    assert art(baked, "body", "north")[1:4].mean() > top[8:12].mean() * 0.95       # the body has its own


def test_joints_are_dark_and_what_is_inside_or_hidden_is_not():
    def leg(**more):
        m = model()
        b = m.bone("body", (0, 20, 0)).box((12, 10, 12), GREY, center=(0, 20, 0))
        b.bone("left_leg", (6, 18, 0), **more).box((4, 16, 4), GREY, center=(8, 12, 0))
        return m.bake()
    alone = model()
    alone.bone("left_leg", (6, 18, 0)).box((4, 16, 4), GREY, center=(8, 12, 0))
    alone = art(alone.bake(), "left_leg", "north")
    inner = art(leg(), "left_leg", "east")             # looks at the body
    assert inner[9:12].mean() < 0.9 * art(leg(), "left_leg", "west")[9:12].mean()
    # A part that shows only now and then does not darken the rest
    saddle = model()
    b = saddle.bone("body", (0, 20, 0)).box((12, 10, 12), GREY, center=(0, 20, 0))
    plain = art(saddle.bake(), "body", "up")
    b.bone("saddle", (0, 25, 0), visible_when="saddled").box((6, 3, 6), GREY, center=(0, 26, 0))
    assert np.abs(art(saddle.bake(), "body", "up") - plain).max() < 1
    # What lies inside another part comes out of it before anybody sees it
    lid = model()
    head = lid.bone("head", (0, 5, 0)).box((10, 10, 10), GREY, center=(0, 5, 0))
    head.bone("lid", (0, 5, -5)).box((3, 3, 0.5), GREY, center=(0, 5, -4.4))
    assert art(lid.bake(), "lid", "north")[2:4, 2:4].mean() > 0.9 * 128


def test_rest_poses_count_for_what_is_up():
    m = model()
    m.bone("b", (0, 5, 0), rotation=(0, 0, 180)).box((10, 10, 10), GREY, center=(0, 5, 0))
    side = art(m.bake(), "b", "north")
    assert side[-1, 5] > 1.1 * side[-3, 5] and side[0, 5] < side[-3, 5]


@pytest.mark.parametrize("value", [-1, 3, "strong"])
def test_wrong_strength(value):
    with pytest.raises(McfaError, match="shade"):
        Model("m", Detail.LITE, shade=value)


MATERIALS = {
    "color": mat.color("#7a5a40"), "scales": mat.scales("#4a6b3c"), "plates": mat.plates("#b7a06a"), "fur": mat.fur("#8a6242"), "tipped": mat.fur("#666", tip="#eee"),
    "feathers": mat.feathers("#5b6f8c"), "tipped feathers": mat.feathers("#ddd", tip="#333"), "cloth": mat.cloth("#7d2f38"), "smooth cloth": mat.cloth("#7d2f38", fold=0),
    "metal": mat.metal(), "wood": mat.wood(), "planks": mat.wood(plank=4, axis="x"), "stone": mat.stone(), "whole stone": mat.stone(crack=0),
    "fade": mat.fade(FLAT, mat.fur("#a87846")), "spots": mat.spots(FLAT, mat.ember()), "stripes": mat.stripes(FLAT, mat.color("#000")),
    "cells": mat.cells("#83858a"), "many cells": mat.cells(["#a33", mat.ember(), "#33a"], 3, 0, vary=0), "lava": mat.cells("#222", seam=mat.glow("#ff7a1a")),
    "bricks": mat.bricks(), "panels": mat.bricks(mat.metal(), 6, 6, shift=0, rivets=True), "no seam": mat.bricks(["#a33", "#33a"], gap=0, seam=mat.ember()), "skin": mat.skin(),
    "old skin": mat.skin("#7d9468", "#c96", 1), "bark": mat.bark(), "leaves": mat.leaves(), "open leaves": mat.leaves(["#c8742a", mat.ember()], holes=0.5), "crystal": mat.crystal(),
    "dull crystal": mat.crystal(glow=0), "picture": mat.picture(FLAT, ["X.o", ".X."], {"o": mat.glow("#f00")}), "small picture": mat.picture(mat.ember(), ["X"], pixel=1, at=(0, 1), glow=1),
    "over": mat.over(mat.stone(), "#fff"), "under": mat.over(FLAT, mat.ember(), "down", amount=0.5, part=True), "from the side": mat.over(FLAT, "#fff", "west"),
    "worn": mat.worn(mat.metal()), "worn paint": mat.worn(FLAT, "#fff", 1), "worn cut": mat.worn(mat.cut(FLAT, lambda p: p.u > 0.5), mat.metal()),
}


@pytest.mark.parametrize("name", MATERIALS)
def test_materials_paint_every_face_of_every_size(name):
    for density, shaded in ((1, True), (2, False), (4, True)):
        for size in ((0.4, 0.4, 0.4), (1, 9, 3), (12, 5, 0)):
            for face, (w, h) in {"north": (0, 1), "west": (2, 1), "up": (0, 2)}.items():
                tw, th = (max(1, round(size[k] * density)) for k in (w, h))
                made = [MATERIALS[name](Patch((3, 4, 5), size, 0, face, tw, th, density, shaded=shaded)) for _ in range(2)]
                a, b = (np.asarray(x[0] if isinstance(x, tuple) else x) for x in made)
                assert a.shape[:2] == (th, tw) and a.shape[2] in (3, 4) and np.isfinite(a).all() and (a == b).all()


def patch(face="north", size=(12, 12, 12), density=2, **more):
    k = {"north": (0, 1), "west": (2, 1), "up": (0, 2)}[face]
    return Patch((0, 0, 0), size, 0, face, *(round(size[i] * density) for i in k), density, **more)


def test_no_contrast_is_flat_and_more_contrast_is_rougher():
    for make in (mat.scales, mat.plates, mat.fur, mat.feathers, mat.cloth, mat.metal, mat.wood, mat.stone, mat.bark, mat.leaves):
        flat, half, full = (np.asarray(make("#808080", contrast=c)(patch(shaded=True))).std() for c in (0, 0.5, 1))
        assert flat < 1e-3 + np.asarray(FLAT(patch())).std() < half < full or flat < half < full, make.__name__


def test_the_model_replaces_the_shade_of_a_material_unless_somebody_asked_for_it():
    rows = lambda m, shaded: np.asarray(m(patch(shaded=shaded))).mean((1, 2))                # noqa: E731
    plain, asked = mat.color("#808080", grain=0), mat.color("#808080", grain=0, shade=0.4)
    assert np.ptp(rows(plain, True)) < 0.01 and np.ptp(rows(plain, False)) > 20 and np.ptp(rows(asked, True)) > 40


def test_fade_runs_over_a_whole_leg():
    m = model(0)
    fade = mat.fade(mat.color("#000", grain=0), mat.color("#fff", grain=0, shade=0, edge=0), "y", 0.4, 0.6)
    body = m.bone("body", (0, 24, 0)).box((10, 8, 16), FLAT, center=(0, 24, 0))
    upper = body.bone("left_upper", (8, 20, 0)).box((4, 10, 4), fade, center=(8, 15, 0))
    upper.bone("left_lower", (8, 10, 0)).box((4, 10, 4), fade, center=(8, 5, 0))
    baked = m.bake()
    assert art(baked, "left_upper", "north")[:12].min() > 250 and art(baked, "left_lower", "north")[-12:].max() < 5


def test_palette():
    p = mat.palette("#4a6b3c")
    light = [float(mat.rgb(c) @ (0.3, 0.6, 0.1)) for c in p[:3]]
    assert p.base == "#4a6b3c" and light[0] < light[1] < light[2]
    r, g, b = mat.rgb(p.shadow) / mat.rgb(p.base)
    assert b > r and b > g                             # the shadow is bluer
    grey = mat.palette("#808080", shift=0)
    assert len({grey.shadow[1:3], grey.shadow[3:5], grey.shadow[5:]}) == 1
    with pytest.raises(McfaError, match="spread"):
        mat.palette("#808080", spread=3)


def test_a_color_may_stand_where_a_material_is_asked(make):
    source = """
m = Model("m", shade=0)
m.bone("b", (0, 4, 0)).box((8, 8, 8), MATERIAL, center=(0, 4, 0))
mod.entity("m", m)"""
    for material in ("mat.fade('#ff0000', '#0000ff')", "mat.spots('#ff0000', '#0000ff')", "mat.stripes('#ff0000', '#0000ff', 'y')", "mat.worn('#ff0000', '#0000ff')"):
        colors = make(source.replace("MATERIAL", material)).entities["m"].model.texture[..., :3].reshape(-1, 3)
        assert (colors[:, 0] > 200).any() and (colors[:, 2] > 200).any(), material


@pytest.mark.parametrize("width, columns", [(2, [0]), (3, [1]), (4, [1, 2]), (5, [2])])
def test_a_small_eye_has_a_pupil(width, columns):
    """Without one it is a lamp. With two texels the pupil is on the side of the nose, which is the right side of the picture for the right eye."""
    color, light = mat.eye(iris="#ffffff", hot="#ffffff")(Patch((0, 0, 0), (width, 3, 1), 0, "north", width, 3, 1))
    dark = color.sum(-1) < 60
    assert [k for k in range(width) if dark[1, k]] == columns and not light[dark].any()


def test_light_tones_keep_their_color():
    """A red that is already full cannot rise with the green: brass became lime green."""
    from colorsys import rgb_to_hls
    p = Patch((0, 0, 0), (12, 12, 12), 0, "north", 24, 24, 2)
    for base in ("#c9983f", "#e0b050", "#40a0d0"):
        made = np.clip(mat.worn(mat.color(base, grain=0), amount=1)(p)[..., :3], 0, 255) / 255
        hues = [rgb_to_hls(*c)[0] * 360 for c in made.reshape(-1, 3).tolist()]
        assert made.max() > 0.98 and np.ptp(hues) < 6, base


def test_cells_run_on_over_an_edge():
    """The last column of one side and the first of the next touch, so they lie mostly in the same cell."""
    many = mat.cells([f"#{k:02x}{255 - k:02x}80" for k in range(0, 256, 5)], 5, 0, vary=0, bulge=0)
    front, side = (np.asarray(many(patch(f, density=4))) for f in ("north", "west"))
    border = min((np.abs(a - b).max(-1) < 30).mean() for a, b in [(front[:, -1], side[:, 0])])
    far = (np.abs(front[:, 0] - side[:, -1]).max(-1) < 30).mean()
    assert border > 0.75 > 0.5 > far


def test_a_list_gives_every_brick_one_color():
    made = np.asarray(mat.bricks(["#ff0000", "#0000ff"], 4, 4, 0, shift=0, vary=0)(patch(density=2)))
    parts = made.reshape(3, 8, 3, 8, 3).swapaxes(1, 2).reshape(9, 64, 3)
    red = parts[..., 0] > parts[..., 2]
    assert ((red.mean(1) == 0) | (red.mean(1) == 1)).all() and 0 < red.mean() < 1


def test_over_lies_on_top_and_hangs_over_the_edge():
    snow = mat.over("#000000", "#ffffff", depth=3)
    top, side = (np.asarray(snow(patch(f, density=2)))[..., 0] > 128 for f in ("up", "north"))
    below = np.asarray(snow(Patch((0, 0, 0), (12, 12, 12), 0, "down", 24, 24, 2)))[..., 0] > 128
    assert top.all() and not below.any() and side[0].all() and not side[12:].any()
    assert len(set(side.sum(0))) > 2                                             # not a straight line
    half = np.asarray(mat.over("#000000", "#ffffff", amount=0.5)(patch("up", density=2)))[..., 0] > 128
    assert 0.2 < half.mean() < 0.8


def test_a_picture_keeps_its_drawing(tmp_path):
    from PIL import Image
    art = np.asarray(mat.picture("#000000", ["X.", ".o"], {"X": "#ff0000", "o": mat.glow("#00ff00")})(patch(size=(8, 8, 8), density=1))[0])
    assert (art[1:4, 1:4, 0] > 150).all() and (art[4:7, 4:7, 1] > 150).all() and art[1:4, 4:7].max() < 30 and art[0].max() < 30
    _, light = mat.picture("#000000", ["X.", ".o"], {"X": "#ff0000", "o": mat.glow("#00ff00")})(patch(size=(8, 8, 8), density=1))
    assert light[1:4, 1:4].max() == 0 < light[4:7, 4:7, 1].min()
    picture = np.zeros((2, 2, 4), np.uint8)
    picture[0, 0] = (0, 0, 255, 255)
    Image.fromarray(picture, "RGBA").save(tmp_path / "x.png")
    made = np.asarray(mat.picture("#ff0000", str(tmp_path / "x.png"), pixel=2)(patch(size=(8, 8, 8), density=1)))
    assert (made[2:4, 2:4] == (0, 0, 255)).all() and (made[2:4, 4:6, 2] < 30).all()


@pytest.mark.parametrize("wrong, text", [
    (lambda: mat.picture("#000", ["Xo"]), "has no color"), (lambda: mat.picture("#000", "none.png"), "does not exist"), (lambda: mat.picture("#000", []), "nothing"),
    (lambda: mat.over("#000", "#fff", "top"), "up"), (lambda: mat.cells("#000", 0), "above 0"), (lambda: mat.bricks(wide=0), "above 0")])
def test_mistakes_in_materials(wrong, text):
    with pytest.raises(McfaError) as e:
        wrong()
    assert text in str(e.value)


def test_what_gives_light_keeps_its_color():
    """The game adds the light to the texture. By day orange must stay orange, and not turn yellow."""
    m = Model("m", Detail.LITE)
    m.bone("b").box((4, 4, 4), mat.glow("#ff7a1a"), center=(0, 2, 0)).box((4, 4, 4), mat.glow("#ff7a1a", 0.5), center=(8, 2, 0)).box((4, 4, 4), "#ff7a1a", center=(16, 2, 0))    # a color will do
    built = m.bake()
    day = built.texture[..., :3].astype(int) + built.glow
    lit = built.glow[..., 0] > 200
    assert lit.any() and np.abs(day[lit] - (255, 122, 26)).max() < 60
    assert (built.texture[..., 0][lit] > 0).all()                                 # something is left when a clip puts the light out
