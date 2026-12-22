"""The maths and the texture: what the preview draws and every exporter writes."""
import itertools

import numpy as np
import pytest

from mcforall import Detail, McfaError, Model, mat, rig, shape
from mcforall.model import ir
from mcforall.model.bake import _pack
from mcforall.model.pose import Surface, bone_matrices, clip_time, light_strength, rotation_matrix, sample

GREY = mat.color("#888888")


def turned(point, *angles):
    return (rotation_matrix(*angles) @ np.array(point, float)).round(6).tolist()


def test_rotation_directions():
    """Seen in game photos: X and Z turn clockwise along their axis, Y the other way."""
    assert turned((0, 1, 0), 90, 0, 0) == [0, 0, -1]
    assert turned((0, 0, -1), 0, 90, 0) == [-1, 0, 0]
    assert turned((1, 0, 0), 0, 0, 90) == [0, -1, 0]


def test_rotation_order_is_x_then_y_then_z():
    step = rotation_matrix(0, 0, 40) @ rotation_matrix(0, 30, 0) @ rotation_matrix(20, 0, 0)
    assert np.allclose(rotation_matrix(20, 30, 40), step)
    assert not np.allclose(rotation_matrix(20, 30, 40), step.T)


def test_child_follows_parent_around_both_pivots():
    m = Model("m", Detail.LITE)
    a = m.bone("a", (0, 10, 0))
    a.box((1, 1, 1), GREY)
    a.bone("b", (4, 10, 0)).box((1, 1, 1), GREY)
    m.clip("c", 1).rotate("a", {0: (0, 0, 90)}).rotate("b", {0: (0, 0, 90)}).move("b", {0: (1, 0, 0)})
    baked = m.bake()
    end = bone_matrices(baked, baked.clips["c"], 0)["b"] @ np.array([6, 10, 0, 1])
    # in b: (6,10) turns around (4,10) to (4,8), moves to (5,8); in a: turns around (0,10) to (-2,5)
    assert end[:3].round(6).tolist() == [-2, 5, 0]


def test_clip_time():
    loop, once = (ir.Clip("c", 2.0, kind, {}) for kind in ("loop", "once"))
    assert [clip_time(loop, t) for t in (-1, 0.5, 2, 5)] == [0, 0.5, 2, 1]
    assert [clip_time(once, t) for t in (0.5, 5)] == [0.5, 2]


def test_sample_is_linear_between_keys():
    keys = [(0.0, (0, 0, 0)), (2.0, (10, 20, 0))]
    assert sample(keys, 0.5) == (2.5, 5, 0)
    assert sample(keys, 9) == (10, 20, 0)


def test_packing_never_overlaps():
    rng = np.random.default_rng(1)
    for count in (1, 7, 90):
        sizes = [tuple(int(v) for v in rng.integers(1, 40, 2)) for _ in range(count)]
        places, width, height = _pack(sizes)
        used = np.zeros((height, width), int)
        for (x, y), (w, h) in zip(places, sizes):
            assert x + w <= width and y + h <= height
            used[y:y + h, x:x + w] += 1
        assert used.max() == 1 and used.sum() == sum(w * h for w, h in sizes)


@pytest.mark.parametrize("detail", list(Detail))
def test_every_face_gets_its_own_paint(probe, detail):
    m = Model("m", detail, shade=0)
    colors = dict(zip(ir.FACES, ("#ff0000", "#00ff00", "#0000ff", "#ffff00", "#00ffff", "#ff00ff")))
    m.bone("a").box((2, 3, 4), {f: mat.color(c, grain=0, shade=0, edge=0) for f, c in colors.items()})
    baked = m.bake()
    sizes = {"north": (2, 3), "south": (2, 3), "east": (4, 3), "west": (4, 3), "up": (2, 4), "down": (2, 4)}
    for face, (u, v, w, h) in baked.bones[0].cubes[0].uv.items():
        assert (w, h) == tuple(s * detail.density for s in sizes[face])
        assert (baked.texture[v:v + h, u:u + w, :3] == mat.rgb(colors[face]).round()).all(), face


def test_open_faces_have_no_texture():
    m = Model("m", Detail.LITE)
    m.bone("a").box((2, 2, 2), {"up": GREY})
    assert list(m.bake().bones[0].cubes[0].uv) == ["up"]


@pytest.mark.parametrize("action, text", [
    (lambda m: (m.bone("a"), m.bone("a")), "two bones called 'a'"),
    (lambda m: m.bone("a").box((1, 1), GREY), "expected three numbers"),
    (lambda m: m.bone("a").box((1, 1, 1), {"top": GREY}), "unknown face 'top'"),
    (lambda m: m.bone("a").box((1, 1, 1), 3), "is not a material"),
    (lambda m: m.bake(), "no visible faces"),
    (lambda m: m.clip("c", 0), "length is 0"),
    (lambda m: m.clip("c", 1).rotate("a", {2: (0, 0, 0)}), "the clip runs from 0 to 1s"),
    (lambda m: m.clip("c", 1).rotate("a", {0: "math.sin(q.anim_time)"}), "expected three numbers"),
    (lambda m: m.clip("c", 1).rotate("a", {0: (0, 0, 0)}, ease="bounce"), "unknown easing"),
])
def test_mistakes_are_explained(action, text):
    with pytest.raises(McfaError) as e:
        action(Model("m", Detail.LITE))
    assert text in str(e.value) and e.value.where and e.value.fix


def test_easing_becomes_straight_lines_that_hit_the_keys():
    m = Model("m", Detail.LITE)
    c = m.clip("c", 1).rotate("a", {0: (0, 0, 0), 1: (100, 0, 0)}, ease="smooth").build()
    keys = c.tracks["a"]["rotation"]
    assert 10 < len(keys) <= 21 and keys[0] == (0, (0, 0, 0)) and keys[-1] == (1, (100, 0, 0))
    assert sample(keys, 0.5)[0] == pytest.approx(50, abs=0.1) and sample(keys, 0.25)[0] == pytest.approx(15.625, abs=0.1)
    assert all(a[1][0] < b[1][0] for a, b in itertools.pairwise(keys))


def test_a_mirrored_bone_is_the_same_on_the_other_side():
    m = Model("m", Detail.STANDARD)
    left = m.bone("left_arm", (4, 8, 1), rotation=(10, 20, 30))
    left.box((2, 6, 3), mat.scales("#446688"), center=(5, 5, 1), rotation=(5, 0, 15)).locator("left_hand", (5, 2, 1))
    left.bone("left_claw", (5, 2, 1)).box((1, 1, 2), mat.claw(), center=(5.5, 1.5, 0))
    right = m.mirror(left)
    assert right.name == "right_arm" and right.locators == {"right_hand": (-5, 2, 1)} and right.pivot == (-4, 8, 1)
    baked = m.bake()
    clip = m.clip("c", 1).rotate("left_arm", {0: (12, -8, 25)}).rotate("right_arm", {0: (12, 8, -25)}).build()
    s = Surface(baked)
    corners, _ = s.at(clip, 0)
    names = [baked.bones[i].name for i in s.bone]

    def picture(side):
        """Where one texel inside every face lies, with the right side flipped onto the left one."""
        out = {}
        for k, name in enumerate(names):
            if name.startswith(side):
                (u, v, w, h), (p0, p1, p2) = s.uv[k], corners[k]
                at = p0 + (0.25 if w > 0 else 0.75) * (p1 - p0) + 0.25 * (p2 - p0)
                out.setdefault((int(min(u, u + w)), int(v)), []).append(at * (-1 if side == "right" else 1, 1, 1))
        return out
    left_side, right_side = picture("left"), picture("right")
    assert set(left_side) == set(right_side)
    for k, points in left_side.items():
        assert np.allclose(sorted(map(tuple, points)), sorted(map(tuple, right_side[k])), atol=1e-6)
    assert sum(len(b.cubes) for b in baked.bones) == 4


def test_mirror_needs_a_side_in_the_name():
    m = Model("m", Detail.LITE)
    with pytest.raises(McfaError, match="which side"):
        m.mirror(m.bone("arm"))


def test_equal_faces_share_texture_and_hidden_ones_cost_nothing():
    def texels(build):
        m = Model("m", Detail.LITE)
        build(m.bone("a"))
        baked = m.bake()
        return sum(abs(w) * h for w, h in {(u, v, w, h): (w, h) for b in baked.bones for c in b.cubes for u, v, w, h in c.uv.values()}.values()), baked
    grain = mat.color("#888888", grain=0.4)
    one, _ = texels(lambda a: a.box((4, 4, 4), grain))
    three, _ = texels(lambda a: [a.box((4, 4, 4), grain, center=(9 * i, 0, 0)) for i in range(3)])
    shared, _ = texels(lambda a: [a.box((4, 4, 4), grain, center=(9 * i, 0, 0), share="x") for i in range(3)])
    assert three == 3 * one and shared == one
    _, inside = texels(lambda a: a.box((8, 8, 8), grain).box((4, 4, 4), grain))
    assert inside.cube_count == 1
    _, half = texels(lambda a: a.box((8, 8, 8), grain).box((4, 8, 4), grain, center=(0, 6, 0)))
    assert set(half.bones[0].cubes[1].uv) == {"north", "south", "east", "west", "up"}


def test_density_per_bone():
    m = Model("m", Detail.EPIC)
    m.bone("a").box((4, 4, 4), mat.color("#888888"))
    m.bone("b", density=0.5).bone("c", (0, 9, 0)).box((4, 4, 4), mat.color("#888888"), center=(0, 9, 0))
    a, _, c = m.bake().bones
    assert abs(a.cubes[0].uv["north"][2]) == 16 and abs(c.cubes[0].uv["north"][2]) == 2


def test_every_material_paints_every_face():
    made = [mat.color("#445566"), mat.scales("#445566", crack=("#a00", "#fa0"), glow=True), mat.plates("#445566"), mat.membrane("#445566"),
            mat.horn(), mat.claw(), mat.ember(), mat.eye(), mat.eye(slit=False), mat.blend(mat.color("#000"), mat.ember(), lambda p: p.v),
            mat.glow(mat.color("#fff"), where=lambda p: p.u), mat.cut(mat.ember(), lambda p: p.u < 0.9)]
    for detail in Detail:
        m = Model("m", detail)
        for i, material in enumerate(made):
            m.bone(f"b{i}").box((3, 5, 2), material, center=(i * 9, 0, 0))
        baked = m.bake()
        assert baked.texture[..., :3].std() > 5 and baked.glow.any()


def test_beam_runs_from_start_to_end():
    for axis, (a, b) in itertools.product("xyz", [((0, 0, 0), (3, 8, -5)), ((1, 9, 2), (-4, 1, 3)), ((0, 5, 0), (0, 5, 9))]):
        if axis != "z" and b == (0, 5, 9):
            continue
        m = Model("m", Detail.LITE)
        m.bone("b").beam(a, b, (1, 1), mat.color("#888888"), axis=axis)
        points = Surface(m.bake()).points().reshape(-1, 3)
        ends = [np.linalg.norm(points - np.array(p), axis=1).min() for p in (a, b)]
        assert ends == pytest.approx([0.5 ** 0.5] * 2, abs=0.01), axis


def test_clip_light_and_reduction():
    c = Model("m", Detail.LITE).clip("c", 1).light("eyes", {0: 1, 1: 0}).rotate("a", lambda t: (30 * t, 0, 0)).build()
    assert len(c.tracks["a"]["rotation"]) == 2                  # a straight line needs two keys
    assert light_strength(c, "eyes", 0) == 1 and light_strength(c, "eyes", 1) == 0
    assert light_strength(c, "eyes", 0.5) == pytest.approx(0.5, abs=0.02) and light_strength(c, "other", 0.5) == 1


def test_rig_parts():
    m = Model("m", Detail.LITE)
    body = m.bone("body", (0, 20, 0))
    tail = rig.chain(body, "tail", rig.curve((0, 20, 4), (0, 18, 12), (0, 20, 20), count=4))
    assert len(tail) == 4 and tail[2].parent is tail[1] and tail.points[0] == (0, 20, 4)
    steps = [np.linalg.norm(np.subtract(*tail.part(i))) for i in range(4)]
    assert max(steps) - min(steps) < 0.1
    leg = rig.leg(body, "left_leg", [(3, 18, 0), (4, 10, 1), (4, 3, -1)])
    assert leg.foot.foot and leg.mirrored().foot.pivot == (-4, 3, -1)
    stone = mat.color("#888888")
    wing = rig.wing(body, "left_wing", (3, 20, 0), 8, 10, (20, 18, 14), (5, 40, 85), stone, stone)
    other = wing.mirrored()
    assert other.side == -1 and other.fingers[2].bones[1].name == "right_wing_finger3_tip" and len(other.webs) == 6
    assert m.bake().texture.shape[0] <= 128


def test_bone_visibility_inherits_and_mirrors():
    m = Model("m", Detail.LITE)
    body = m.bone("body")
    body.box((4, 4, 4), GREY)
    gear = body.bone("left_gear", (2, 2, 0), visible_when="saddled")
    gear.box((1, 1, 1), GREY, center=(2, 2, 0))
    strap = gear.bone("left_strap", (2, 1, 0))
    strap.box((1, 1, 1), GREY, center=(2, 1, 0))
    bare = body.bone("wild_mane", (0, 3, 0), visible_when="!saddled")
    bare.box((2, 1, 2), GREY, center=(0, 3, 0))
    m.mirror(gear)
    baked = m.bake()
    assert baked.flags == ["saddled"]
    assert {b.name: b.visible_when for b in baked.bones} == {
        "body": None,
        "left_gear": "saddled",
        "left_strap": "saddled",
        "wild_mane": "!saddled",
        "right_gear": "saddled",
        "right_strap": "saddled",
    }
    assert ir.is_visible(None, set())
    assert not ir.is_visible("saddled", set())
    assert ir.is_visible("saddled", {"saddled"})
    assert ir.is_visible("!saddled", set())
    assert not ir.is_visible("!saddled", {"saddled"})
    assert ir.is_visible("saddled", {"saddled": True})
    assert not ir.is_visible("saddled", {"saddled": False})


def test_invalid_visibility_flag_rejected():
    m = Model("m", Detail.LITE)
    with pytest.raises(McfaError, match="not allowed"):
        m.bone("bad", visible_when="Bad Flag")
    with pytest.raises(McfaError, match="not allowed"):
        m.bone("bad2", visible_when="!")


def test_flags_cannot_take_the_names_of_the_clips_on_bedrock():
    with pytest.raises(McfaError, match="is taken"):
        Model("m").bone("a", visible_when="!pose")


def test_material_shape_errors_explain_expected_rgb_glow():
    def bad_mask_glow(p):
        return np.full((*p.shape, 3), 120.0), np.ones(p.shape)

    def bad_color_shape(p):
        return np.ones(p.shape)

    m1 = Model("m1", Detail.LITE)
    m1.bone("a").box((2, 2, 2), bad_mask_glow)
    with pytest.raises(McfaError, match=r"glow with shape \(2, 2\), expected \(2, 2, 3\)"):
        m1.bake()

    m2 = Model("m2", Detail.LITE)
    m2.bone("a").box((2, 2, 2), bad_color_shape)
    with pytest.raises(McfaError, match=r"colors with shape \(2, 2\), expected \(2, 2, 3\)"):
        m2.bake()


def test_a_star_stands_for_the_other_faces():
    red = mat.color("#ff0000")
    b = Model("m").bone("b").box((4, 4, 4), {"*": GREY, "north": red}).box((4, 4, 4), {"up": GREY})
    assert b.cubes[0].faces == {f: red if f == "north" else GREY for f in ir.FACES} and list(b.cubes[1].faces) == ["up"]


def test_an_edge_wears_only_where_it_stands_out():
    seen = {}

    def look(name):
        def paint(p):
            seen.setdefault((name, p.face), p.rim(1))
            return np.full((*p.shape, 3), 100.0)
        return paint
    m = Model("m", Detail.STANDARD, density=1)
    a = m.bone("a")
    a.box((8, 8, 8), look("low"), center=(0, 4, 0)).box((8, 8, 8), look("high"), center=(0, 12, 0))      # two that go on in each other
    b = m.bone("b", pivot=(40, 0, 0))
    shape.round(b, (8, 8, 8), look("round"))
    m.bake()
    assert seen["high", "north"][0].min() == 1 and seen["high", "north"][-1, 1:-1].max() == 0 and seen["low", "north"][0, 1:-1].max() == 0
    assert seen["low", "north"][3, 0] == 1 and seen["low", "north"][3, 3] == 0
    assert 0 < seen["round", "north"].max() < 1


def test_sides_have_the_names_of_the_body():
    m = Model("m", Detail.LITE)
    m.bone("a").box((4, 4, 4), {"left": "#ff0000", "front": "#00ff00", "*": "#0000ff"})
    faces = m._bones[0].cubes[0].faces
    assert list(faces) == ["north", "south", "east", "west", "up", "down"] and faces["south"] is faces["east"] is not faces["west"]
    cube = m.bake().bones[0].cubes[0]
    x, y, w, h = cube.uv["west"]                       # +X, its own left
    assert m.bake().texture[y, min(x, x + w), 0] > 150
    with pytest.raises(McfaError, match="unknown face 'middle'"):
        m.bone("b").box((1, 1, 1), {"middle": "#ff0000"})


def test_a_bone_can_stand_for_a_locator(make):
    e = make("""
from mcforall import behavior as b, fx
m = Model('m')
m.bone('back', pivot=(0, 4, 0)).box((6, 8, 10), STONE, center=(0, 8, 1))
m.bone('lamp', pivot=(0, 20, 0)).box((2, 2, 2), STONE, center=(0, 21, 0))
m.bone('empty', pivot=(0, 30, 0))
m.clip('idle', 2, loop=True).effect('puff', 'empty')
mod.effect('puff', fx.burst())
mod.entity('m', m, seats='back', behavior=[b.wander(), b.ride()], effects=[fx.light('lamp', 9)])
""").entities["m"]
    assert {n: p for b in e.model.bones for n, p in b.locators.items()} == {"back": (0, 12, 1), "lamp": (0, 21, 0), "empty": (0, 30, 0)}


def test_one_number_is_enough_for_a_size():
    made = []
    for one, two, three in ((4, 2, 6), ((4, 4, 4), (2, 2), (6, 6, 6))):
        bone = Model("m").bone("a").box(one, "#808080").beam((0, 0, 0), (0, 9, 0), two, "#808080", axis="y")
        shape.row(shape.ring(shape.round(bone, three, "#808080", center=(0, 20, 0)), 9, two, "#808080"), [(0, 30, 0)], one, "#808080")
        shape.eyes(bone, two, mat.eye(), "#808080", v=0.5)
        made.append([(c.origin, c.size) for b in bone.model._bones for c in b.cubes])
    assert made[0] == made[1] and len(made[0]) > 20


def test_a_piece_knows_how_the_whole_shape_runs():
    """Wood grain runs along a barrel or a short beam, also where the pieces that they are made of are short."""
    from mcforall import shape
    seen = {}

    def look(p):
        seen.setdefault(p.longest, set()).add(p.face)
        return np.full((*p.shape, 3), 120.0)
    m = Model("m")
    shape.loft(m.bone("a"), [((-9, 7, 0), 12, 12), ((0, 7, 0), 14, 14), ((9, 7, 0), 12, 12)], look, round=0.3)
    shape.round(m.bone("b"), (20, 14, 14), look, center=(0, 40, 0))
    m.bone("c").beam((-1, 80, 0), (1, 80, 0), 6, look, axis="x")
    m.bake()
    assert set(seen) == {"x"} and len(seen["x"]) == 6


@pytest.mark.parametrize("center, far", [((0, 0, 8), 0), ((0, 0, -8), -1)])
def test_a_feather_is_round_at_the_end_away_from_its_pivot(center, far):
    m = Model("m")
    m.bone("tail").box((5, 0, 14), {"up": mat.feather("#804020", "#ffffff", bars="#000000")}, center=center)
    model = m.bake()
    x, y, w, h = model.bones[0].cubes[0].uv["up"]
    art = model.texture[y:y + h, x:x + w].astype(float)
    end, root = art[far], art[-1 - far]
    assert end[0, 3] == 0 and root[0, 3] == 255 and end[w // 2, 3] == 255          # corners gone at the end only
    assert end[w // 2, :3].mean() > root[w // 2, :3].mean() + 60                 # and the tip has its color
