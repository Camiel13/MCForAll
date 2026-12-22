"""Effects and sounds, up to the files that the game reads."""
import json

import numpy as np
import pytest

from conftest import each
from mcforall import Model, fx, mat, sound
from mcforall.check.checks import check
from mcforall.errors import McfaError
from mcforall.export.bedrock import pack_files
from mcforall.export.java import java_files
from mcforall.fx.effect import at
from mcforall.fx.sprites import SPRITES, Sheet
from mcforall.preview.effects import Swarm
from mcforall.project import Mod, activate


@pytest.fixture
def loud(tmp_path):
    """A mod with a creature that breathes fire with a sound."""
    m = Mod("test", "Test", "0.1.0", root=tmp_path)
    with activate(m):
        m.sound("puff", sound.fire(0.3), distance=20)
        m.effect("flames", fx.fire_breath(length=6, sound="puff"))
        m.effect("boom", fx.explosion(size=2, palette="frost", sound="puff"))
        toad = Model("toad")
        body = toad.bone("body", (0, 4, 0))
        body.box((6, 5, 6), mat.color("#557733"), center=(0, 3, 0))
        body.locator("mouth", (0, 4, -3))
        toad.clip("spit", 1.0).rotate(body, {0: (0, 0, 0), 1: (0, 0, 0)}).effect("flames", "mouth", 0.2, 0.8).sound("entity.frog.eat", at=0.1)
        m.entity("toad", toad)
    return m


def test_both_platforms_get_every_effect_and_sound(loud):
    java, bedrock = java_files(loud), pack_files(loud)
    flames = json.loads(java["mcforall/effects/flames.json"])
    n = len(flames["emitters"])
    assert flames["sounds"] == [[0, "test:puff", 1.6, 1, 20]] and n >= 4
    assert [f"particles/flames_{i}.particle.json" in bedrock for i in range(n)] == [True] * n
    assert java["assets/test/sounds/puff_0.ogg"] == bedrock["sounds/test/puff_0.ogg"] and java["assets/test/sounds/puff_0.ogg"][:4] == b"OggS"
    assert "test:puff" in json.loads(bedrock["sounds/sound_definitions.json"])["sound_definitions"]
    clip = json.loads(java["mcforall/entities/toad.json"])["rig"]["clips"][0]
    assert clip["effects"] == [[0.2, 0.8, "test:flames", "mouth"]] and clip["sounds"] == [[0.1, "minecraft:entity.frog.eat", 1, 1, 0]]
    animation = json.loads(bedrock["animations/toad.animation.json"])["animations"]["animation.test.toad.spit"]
    assert sum(len(v) for v in animation["particle_effects"].values()) == n
    entity = json.loads(bedrock["entity/toad.entity.json"])["minecraft:client_entity"]["description"]
    assert entity["particle_effects"]["flames_0"] == "test:flames_0"


def test_the_same_mod_gives_the_same_files(loud):
    assert pack_files(loud) == pack_files(loud)


def test_check_finds_names_that_do_not_exist(loud):
    c = loud.entities["toad"].model.clips["spit"]
    c.effects.append((0.0, 1.0, "nothing", "elbow"))
    c.sounds.append((0.0, "squeak", 1.0, 1.0))
    causes = " ".join(i.cause for i in check(loud) if i.level == "error")
    assert "no effect 'nothing'" in causes and "'elbow'" in causes and "no sound 'squeak'" in causes


def test_a_blast_changes_no_blocks_unless_asked():
    assert [e.of(fx.Blast)[0].blocks for e in (fx.explosion(), fx.explosion(blocks=True))] == [False, True] and not fx.explosion(strength=0).of(fx.Blast)


def test_mistakes_are_explained():
    for wrong, word in ((lambda: fx.particles("fog", rate=1), "sprite"), (lambda: fx.particles("smoke"), "burst"),
                        (lambda: fx.particles("smoke", rate=1, color="red"), "color"), (lambda: fx.explosion(palette="mud"), "palette")):
        with pytest.raises(McfaError, match=word):
            wrong()


def test_fire_reaches_about_as_far_as_asked():
    swarm = Swarm(fx.fire_breath(length=10), floor=None)
    far = 0.0
    for _ in range(40):
        swarm.step()
        far = max([far] + [p["at"][2] for p in swarm.live if p["emitter"].sprite == "flame" and at(p["emitter"].color, p["age"] / p["life"])[3] > 0.2])
    assert 7 < far < 13


def test_light_adds_and_smoke_covers():
    sheet = Sheet([fx.particles(n, burst=1, light=n not in ("smoke", "chunk")) for n in SPRITES])
    x, y, size, _, _ = sheet.place["glow", True]
    glow = sheet.java[y:y + size, x:x + size]
    x, y, size, _, _ = sheet.place["smoke", False]
    smoke = sheet.java[y:y + size, x:x + size]
    assert glow[..., 3].max() == 0 and glow[..., 0].max() > 200
    assert smoke[..., 3].max() > 150 and (smoke[..., 0] <= smoke[..., 3]).all()


def test_sounds_are_clean():
    for s in (sound.roar(0.5), sound.wing_beat(), sound.fire(0.6), sound.explosion(2), sound.snap(), sound.thud()):
        x = s.samples
        assert 0.5 < np.abs(x).max() <= 1 and abs(x[0]) < 0.01 and abs(x[-1]) < 0.01 and np.sqrt((x ** 2).mean()) > 0.05


@each("around", ["up", "forward", "any"])
def test_bedrock_goes_around_as_the_preview_does(around):
    """The formula in the pack, worked out here, against fx.Orbit.place."""
    import math
    from mcforall.export.effects import _around
    orbit = fx.Orbit(radius={0: 3, 1: 0.5}, rise={0: 0, 1: 2}, turn=140, arms=3, sweep=90, around=around)
    e = fx.particles("glow", rate=5, life=2, orbit=orbit)
    formulas = _around(e)

    class V:
        particle_random_1, particle_random_2, particle_random_3, particle_random_4 = 0.3, 0.5, 0.8, 0.1
        particle_age, emitter_age, scale = 0.7, 1.9, 1.5
        fx, fy, fz, sx, sy, sz, ux, uy, uz = 0, 0, 1, 1, 0, 0, 0, 1, 0
        far, rise = at(orbit.radius, 0.35), at(orbit.rise, 0.35)

    class M:
        cos, sin = staticmethod(lambda d: math.cos(math.radians(d))), staticmethod(lambda d: math.sin(math.radians(d)))
        acos, floor = staticmethod(lambda x: math.degrees(math.acos(x))), staticmethod(math.floor)
    got = [eval(f, {"v": V, "math": M}) for f in formulas]
    a, b = math.radians(0.3 * 360), math.acos(1 - 2 * 0.8)
    axis = np.array([math.cos(a) * math.sin(b), math.cos(b), math.sin(a) * math.sin(b)])
    side = np.array([-math.sin(a), 0, math.cos(a)])
    axes = {"up": ((1, 0, 0), (0, 0, 1), (0, 1, 0)), "forward": ((1, 0, 0), (0, 1, 0), (0, 0, 1)), "any": (side, np.cross(axis, side), axis)}[around]
    assert np.allclose(got, np.array(orbit.place(axes, 120 + 90 * 1.2 + 140 * 0.7, 0.35)) * 1.5, atol=1e-3)


def test_your_own_sprite(tmp_path):
    from PIL import Image
    from mcforall.fx.sprites import art
    x = fx.sprite(["X.", ".x"], ["55", "55"])
    pictures = x.pictures
    assert x.size == 2 and len(pictures) == 2 and pictures[0][0, 0].tolist() == [1, 1, 1, 1] and pictures[0][0, 1, 3] == 0
    assert pictures[0][1, 1, 0] < 1 and pictures[1][0, 0, 3] == 0.5
    strip = np.zeros((16, 8, 4), np.uint8)
    strip[:8], strip[8:] = (255, 0, 0, 255), (0, 0, 255, 255)
    Image.fromarray(strip, "RGBA").save(tmp_path / "a.png")
    own = fx.sprite(tmp_path / "a.png")
    assert (own.size, len(own.pictures)) == (8, 2)
    round_one = fx.sprite(lambda x, y, r, a: r < 0.8, size=12)
    sheet = Sheet([fx.particles(n, burst=1, light=light) for n, light in ((own, True), (round_one, True), ("glow", True), (own, False))])
    x0, y0, side, step, frames = sheet.place[own, True]
    assert sheet.bedrock[y0, x0].tolist() == [255, 0, 0, 255] and sheet.bedrock[y0, x0 + step].tolist() == [0, 0, 255, 255] and art(own)[2] == frames == 2
    assert fx.particles(own, burst=1).light is False and fx.particles("star", burst=1).light is True
    assert fx.sprite(["X.", ".x"], ["55", "55"]) == x and hash(x) == hash(fx.sprite(["X.", ".x"], ["55", "55"])) and x != own


@each("wrong, text", [
    (lambda: fx.sprite(), "rows"), (lambda: fx.sprite("no.png"), "does not exist"), (lambda: fx.sprite(["X"]), "2 to 64"), (lambda: fx.particles("blob", burst=1), "fx.sprite"),
    (lambda: fx.particles("glow", burst=1, orbit=3), "fx.Orbit"), (lambda: fx.particles("glow", burst=1, speed=2, orbit=fx.Orbit()), "leave those out"),
    (lambda: fx.Orbit(around="down"), "forward"), (lambda: fx.Orbit(radius="big"), "radius=2"), (lambda: fx.burst(color=[]), "color")])
def test_mistakes_in_your_own_effects(wrong, text):
    with pytest.raises(McfaError) as e:
        wrong()
    assert text in str(e.value)


@each("name", ["arc", "aura", "burst", "circle", "confetti", "fall", "fire", "fireworks", "gather", "lightning", "pillar", "ray", "slash", "splash", "swarm", "trail", "wave", "whirl"])
def test_general_effects_end_and_stay_small(name):
    effect = getattr(fx, name)()
    swarm, most = Swarm(effect), 0
    while swarm.time < effect.lasts() + 0.2:
        swarm.step()
        most = max(most, len(swarm.live))
    assert not swarm.live and 0 < most <= effect.most() * 1.05 + 1 and most < 350


def test_what_moves_leaves_a_trail():
    swarm = Swarm(fx.trail(), moving=(0, 0, 4))
    while swarm.time < 1.5:
        swarm.step()
    z = np.array([p["at"][2] for p in swarm.live])
    assert z.max() > 5.5 and 1.5 < z.max() - z.min() < 3.2
    glued = Swarm(fx.Effect([fx.particles("glow", rate=20, life=1, attach=True)]), moving=(0, 0, 4))
    while glued.time < 1.5:
        glued.step()
    assert all(abs(p["at"][2] - glued.place[2]) < 0.21 for p in glued.live)


def _run(emitter, seconds, **how):
    """What is there after some seconds, of an effect with one kind of particle."""
    swarm = Swarm(fx.Effect([emitter]), (0, 1, 0), **how)
    seen = []
    while swarm.time < seconds - 1e-6:
        swarm.step()
        seen.append([(p["emitter"], p["at"].copy()) for p in swarm.live])
    return seen


def test_a_particle_leaves_others_behind():
    smoke, stars = fx.particles("smoke", rate=20, life=0.5), fx.particles("star", burst=12, life=1, speed=3, spread=180)
    rocket = fx.particles("ember", burst=1, life=1, speed=8, trail=smoke, end=stars)
    seen = _run(rocket, 1.6)
    line = [at[1] for e, at in seen[17] if e is smoke]
    assert 8 <= len(line) <= 11 and max(line) - min(line) > 3                 # half a second of its way
    late = [at for e, at in seen[-1] if e is stars]
    assert len(late) == 12 and 7 < np.mean(late, axis=0)[1] < 9 and np.std(late, axis=0).min() > 0.5
    assert rocket.lasts() == 2 and 20 < rocket.alive() < 26 and [k for k, _ in rocket.family()] == ["", "t", "e"]


def test_a_particle_jumps_slides_or_ends_where_it_lands():
    def high(**how):
        return [at[1] for moment in _run(fx.particles("chunk", burst=1, life=3, speed=6, gravity=20, **how), 2.9) for e, at in moment if e.sprite == "chunk"]
    jumps, stays, ends = high(collide=True, bounce=0.6), high(collide=True), high(collide="end", end=fx.particles("ring", burst=1, life=0.4))
    landed = stays.index(0.0, 1)                                                          # it begins on the ground
    assert 0.2 < max(jumps[landed + 1:]) < 0.5 and max(stays[landed:]) == 0 and len(ends) == landed


def test_a_leaf_sways_about_as_far_as_asked():
    x = np.array([m[0][1][0] for m in _run(fx.particles("leaf", burst=1, life=9, sway=(0.5, 2), drag=0.01), 8)])
    x -= np.polyval(np.polyfit(range(len(x)), x, 1), range(len(x)))                       # without where it drifts to
    assert 0.35 < x.max() < 0.75 and -0.75 < x.min() < -0.35


def test_bedrock_stretches_and_turns_pages_as_the_preview_does():
    """The formulas of the pack, worked out here."""
    import math
    from mcforall.export.effects import _frame, _height
    e = fx.particles("spark", burst=1, speed=(4, 8), drag=1.5, gravity=9, life=1, size=0.2, stretch=0.05, facing="speed", film=12)

    class V:
        particle_random_1, particle_random_4, particle_age, particle_lifetime, size, scale = 0.6, 0.5, 0.0, 1.0, 0.1, 1.0

    class M:
        exp, floor, min, mod = math.exp, math.floor, min, math.fmod
    for age in (0.0, 0.1):
        V.particle_age = age
        assert abs(eval(_height(e), {"v": V, "math": M}) - 0.1 * e.aspect(0.2, 6 * math.exp(-1.5 * age) + 9 * age / 2)) < 1e-3
    assert eval(_frame(e, 8), {"v": V, "math": M}) == 6                       # 0.6 of 8 pictures, and 0.1 second of 12
    V.particle_age = 0.99
    assert eval(_frame(fx.particles("puff", burst=1, film="life"), 8), {"v": V, "math": M}) == 7


def test_lines_reach_to_where_they_are_aimed(make):
    line = [(0, 0, 2, 0, 0, 1, 4), (0, 0, 6, 0, 0, 1, 4)]
    e = fx.particles("beam", paths=[line], along=True, life=1, size=0.2)
    assert e.along == 8 and fx.Effect([e]).reach() == 8 and fx.arc(length=5).reach() == pytest.approx(5, abs=0.2) and fx.lightning().reach() == 0
    swarm = Swarm(fx.Effect([e, fx.particles("glow", burst=1, there=True)]), (1, 0, 0))
    swarm.step()
    assert [p["at"].round(3).tolist() for p in swarm.live] == [[2, 0, 0], [6, 0, 0], [8, 0, 0]] and all(p["way"].round(3).tolist() == [1, 0, 0] for p in swarm.live[:2])
    project = make("""from mcforall import fx
mod.effect('zap', fx.arc(length=6))
mod.effect('rocket', fx.fireworks())
""")
    data = json.loads(java_files(project)["mcforall/effects/zap.json"])
    assert [e.get("there", False) for e in data["emitters"][-3:]] == [False, True, True] and data["emitters"][0]["along"] == pytest.approx(6, abs=0.2)
    pack = pack_files(project)
    rocket = json.loads(pack["particles/rocket_0.particle.json"])["particle_effect"]
    assert rocket["events"]["trail"]["particle_effect"] == {"effect": "made:rocket_0t", "type": "particle"} and "particles/rocket_0t.particle.json" in pack
    assert json.loads(pack["particles/rocket_0t.particle.json"])["particle_effect"]["components"]["minecraft:emitter_rate_manual"]
    assert check(project) == []


@each("wrong, text", [
    (lambda: fx.particles("glow", burst=1, bounce=0.5), "collide=True"), (lambda: fx.particles("glow", burst=1, collide="yes"), "bounce"), (lambda: fx.particles("glow", burst=1, sway=3), "sway=(0.4, 2)"),
    (lambda: fx.particles("glow", burst=1, film="slow"), "film"), (lambda: fx.particles("glow", burst=1, stretch=0.1), "speed"), (lambda: fx.particles("ring", burst=1, tall=2, facing="ground"), "upright"),
    (lambda: fx.particles("glow", burst=1, tall=20), "1 to 8"), (lambda: fx.particles("glow", burst=1, trail=fx.particles("glow", burst=3)), "rate=20"),
    (lambda: fx.particles("glow", burst=1, end="boom"), "burst=12"), (lambda: fx.particles("glow", burst=1, along=True), "paths"), (lambda: fx.lightning(strikes=0), "1 to 6"), (lambda: fx.arc(strikes=40), "1 to 12")])
def test_mistakes_with_rich_particles(wrong, text):
    with pytest.raises(McfaError) as e:
        wrong()
    assert text in str(e.value)


@each("side, place, size", [("top", (3.0, 0.0, 1.0), (1.0, 0.8)), ("top", (0.2, 0, 0.1), (4, 4)), ("x", (2.0, -0.5, 0.7), (1.5, 0.5)), ("z", (-0.6, -0.5, -1.2), (0.5, 0.5)), ("x", (2.6, 0, 0), (1, 1))])
def test_bedrock_cuts_a_picture_to_the_block_under_it(side, place, size):
    """Every corner of what the pack draws shows what is straight above it in the picture. How a picture hangs that faces x, y or z is as the editor Snowstorm draws it."""
    import math
    from mcforall.export.effects import _cut, sheet
    from mcforall.project import Mod
    m = Mod("tt", "T", "1.0.0")
    m.effect("mark", fx.Effect([fx.particles("scorch", burst=1, life=2, size=4.6, facing="ground")]))
    e = m.effects["mark"].emitters[0]
    assert e.lies() and not fx.particles("ring", rate=2, facing="ground").lies()
    art, half = sheet(m), 2.3
    c = _cut("t:mark_0_" + side, e, art, "x", side)["particle_effect"]["components"]

    class V:
        x, z, a, b, part, scale, particle_random_1, particle_age, particle_lifetime = -place[0], -place[2], size[0], size[1], 1, 1, 0, 0, 1
    V.size = half

    class M:
        max, min, abs, floor, clamp = max, min, abs, math.floor, staticmethod(lambda x, low, high: max(low, min(high, x)))

    def out(x):
        return float(eval(x, {"v": V, "math": M})) if isinstance(x, str) else float(x)
    look = c["minecraft:particle_appearance_billboard"]
    wide, high = map(out, look["size"])
    u, v = map(out, look["uv"]["uv"])
    du, dv = map(out, look["uv"]["uv_size"])
    turn = math.radians(c.get("minecraft:particle_initial_spin", {"rotation": 0})["rotation"])
    right, up = {"emitter_transform_xz": ((1, 0, 0), (0, 0, -1)), "emitter_transform_xy": ((1, 0, 0), (0, 1, 0)), "emitter_transform_yz": ((0, 0, -1), (0, 1, 0))}[look["facing_camera_mode"]]
    right, up = np.array(right) * math.cos(turn) + np.array(up) * math.sin(turn), np.array(up) * math.cos(turn) - np.array(right) * math.sin(turn)
    middle = np.array(place) + [out(x) for x in c["minecraft:particle_motion_parametric"]["relative_position"]]
    x0, y0, pixels, *_ = art.place[e.sprite, e.light]
    if side == "x" and place[0] > half:
        assert wide * high == 0                       # the picture does not come that far
        return
    seen = []
    for i in (-1, 1):
        for j in (-1, 1):
            at = middle + right * wide * i + up * high * j
            seen.append(at)
            shows = (u + du * (i + 1) / 2 - x0) / pixels, (v + dv * (1 - j) / 2 - y0) / pixels
            assert np.allclose(shows, ((at[0] / half + 1) / 2, (at[2] / half + 1) / 2), atol=0.02), (at, shows)
    seen = np.array(seen) - place
    room = {"top": (size[0], 0, size[1]), "x": (0, size[1], size[0]), "z": (size[0], size[1], 0)}[side]
    assert (np.abs(seen) <= np.array(room) + 1e-6).all() and (np.abs(np.array(seen) + place)[:, [0, 2]] <= half + 1e-6).all()


def test_a_mark_lies_on_the_ground_and_not_above_it():
    for what in (fx.explosion(3, phases=fx.PHASES), fx.circle(), fx.wave(), fx.lightning(), fx.pillar(), fx.splash(), fx.fall("drop")):
        for e in what.emitters:
            assert all(x.facing != "ground" or not x.ahead for _, x in e.family())
    with pytest.raises(McfaError) as wrong:
        fx.particles("ring", burst=1, facing="ground", ahead=0.5)
    assert 'facing="level"' in str(wrong.value)
    assert fx.wave(facing="level", ahead=2).emitters[0].ahead == 2


def test_what_lies_level_is_lifted(tmp_path):
    """A ring that begins ahead of a creature that looks north would still lie at its feet."""
    from mcforall.export.effects import _around
    e = fx.particles("ring", burst=1, life=1, facing="level", ahead=0.5)
    swarm = Swarm(fx.Effect([e]), (0, 0, 1))
    swarm.step()
    assert np.allclose(swarm.live[0]["at"], (0, 0.5, 0))
    e = fx.particles("ring", burst=1, life=1, facing="level", ahead=0.5, orbit=fx.Orbit(radius=0))
    assert ["0.5" in f for f in _around(e)] == [False, True, False]


def test_claws_are_beside_each_other():
    marks = [e for e in fx.slash(size=2, marks=3).emitters if e.sprite == "slash"]
    assert [round(at(e.size, 0.4), 2) for e in marks] == [2, 1.46, 0.92]
    with pytest.raises(McfaError):
        fx.slash(marks=0)


def test_a_clip_takes_effects_and_sounds_as_they_are(make):
    project = make("""from mcforall import fx, sound
m = Model('m')
b = m.bone('b').box(8, STONE, center=(0, 4, 0)).locator('top', (0, 8, 0))
step, puff = sound.step('stone', seed=1), fx.burst('spark', '#ffd27a', 6)
c = m.clip('go', 1, loop=True)
c.sound(step, 0.1).sound(step, 0.6).sound([sound.roar(0.3), sound.roar(0.4)], 0.3).sound('entity.wolf.growl').effect(puff, 'top', 0.2, 0.4).effect(puff, 'top', 0.6, 0.7)
mod.entity('m', m)
mod.entity('n', m)
""")
    assert check(project) == []
    clip = project.entities["m"].model.clips["go"]
    growl, first, roar, second = (s[1] for s in clip.sounds)                 # in the order of their time
    assert growl == "entity.wolf.growl" and first == second != roar and {first, roar} <= set(project.sounds)
    assert clip.effects[0][2] == clip.effects[1][2] and clip.effects[0][2] in project.effects
    assert all(isinstance(x, str) for e in project.entities.values() for s in e.model.clips["go"].sounds for x in s[1:2])


def test_an_effect_in_the_wrong_place_says_so():
    with pytest.raises(McfaError, match="first the effect|not a locator"):
        fx.loop("body", fx.mist("#a8d8e8"))


def test_color_sprite_and_numbers_come_in_any_order():
    same = [(fx.wave("#59e0c8", 3), fx.wave(3, "#59e0c8")), (fx.burst("spark", "#59e0c8", 4, 0.3), fx.burst("#59e0c8", 4, "spark", 0.3)), (fx.gather(color="#59e0c8"), fx.gather("#59e0c8")),
            (fx.circle(("#fff", "#59e0c8"), 2, 1.5), fx.circle(2, 1.5, ("#fff", "#59e0c8"))), (fx.aura("star", "#59e0c8", 2), fx.aura(2, color="#59e0c8")), (fx.wave(radius=2), fx.wave(2)),
            (fx.rubble("dirt"), fx.rubble(block="dirt")), (fx.rubble(9, (0.1, 0.3)), fx.rubble(count=9, size=(0.1, 0.3))), (fx.explosion("soul", 4), fx.explosion(4, "soul")),
            (fx.flash(3, tuple(fx.palette("frost"))), fx.flash(3, "frost")), (fx.fire_breath(6), fx.fire_breath(length=6))]
    for a, b in same:
        assert a == b
    for wrong in (lambda: fx.wave("#fff", "#000"), lambda: fx.wave("#fff", color="#000"), lambda: fx.splash("#fff", 1, 2)):
        with pytest.raises(TypeError):
            wrong()


def test_what_is_last_may_be_left_out(make):
    """Sounds without volume, a light of one number: an effect that passes the checks can also be built."""
    from mcforall.export.java import java_files
    project = make("from mcforall import fx, sound\nmod.effect('a', fx.Effect(fx.particles('glow', burst=3), sounds=[(0.2, sound.hit()), 'block.bell.use'], glow=9, shake=(0.3, 1)))")
    a = project.effects["a"]
    assert [(t, *how) for t, _, *how in a.sounds] == [(0.2, 1.0, 1.0), (0.0, 1.0, 1.0)] and a.parts == [fx.Glow(9, 0.5, 0.0), fx.Shake(0.3, 1, 16.0)]
    assert "mcforall/effects/a.json" in java_files(project)
    for wrong in ({"sounds": [(0.2,)]}, {"sounds": [("late", "block.bell.use")]}, {"shake": (1, 2, 3, 4)}, {"glow": ("bright",)}):
        with pytest.raises(McfaError):
            fx.Effect([], **wrong)


def test_every_part_has_its_own_moment(make):
    """Two blows, light that comes back, and a camera: + keeps them all and .after moves them all."""
    both = fx.explosion(2) + (fx.explosion(3) + fx.fade() + fx.camera(fx.shot(hold=1))).after(1.5)
    assert [(p.kind, p.start) for p in both.parts if p.kind in ("blast", "shake", "fade", "camera")] == [("shake", 0), ("blast", 0), ("shake", 1.5), ("blast", 1.5), ("fade", 1.5), ("camera", 1.5)]
    assert both.over() == pytest.approx(max(both.lasts(), 1.5 + 1 + 1 + 0.6))
    mod = make("from mcforall import fx\nmod.fog('gas')\nmod.effect('a', fx.haze('gas', 3) + fx.view('front', 2) + fx.title('Hi', color='#ff8000') + fx.camera(fx.circling(turn=90, seconds=3)))")
    parts = json.loads(java_files(mod)["mcforall/effects/a.json"])["parts"]
    assert [p["kind"] for p in parts] == ["haze", "view", "title", "camera"] and parts[0]["fog"] == "made:gas" and parts[1]["of"] == "third_person_front" and parts[2]["color"] == 0xff8000
    shots = parts[3]["shots"]
    assert shots[0]["at"] == [-6, 2, 0] and shots[0]["seconds"] == 0 and shots[-1]["at"][2] == pytest.approx(-6, abs=0.01) and sum(s["seconds"] for s in shots) == pytest.approx(3, abs=0.01)


@each("wrong, word", [
    (lambda: fx.fade(into=0, hold=0, out=0.2), "half a second"), (lambda: fx.camera(), "places"), (lambda: fx.camera((1, 2, 3)), "fx.shot"),
    (lambda: fx.shot(ease="wobbly"), "in_out_"), (lambda: fx.shot((0, 1, 0)), "stands on"), (lambda: fx.shot((1, 2)), "ahead"), (lambda: fx.view("above"), "behind"),
    (lambda: fx.lock(look=False, walk=False), "nothing"), (lambda: fx.hide("hearts"), "hotbar"), (lambda: fx.sense("drunk"), "nausea"), (lambda: fx.title(), "words"),
    (lambda: fx.shake(99), "0 to 10"), (lambda: fx.view(seconds=900), "0.1 to 120"), (lambda: fx.fade(radius=-1), "radius"), (lambda: fx.Effect(blast=fx.Flash()), "Blast"),
    (lambda: fx.Effect(parts=[fx.shake()]), r"\+"),
])
def test_mistakes_on_the_screen_are_explained(wrong, word):
    with pytest.raises(McfaError, match=word):
        wrong()


def test_a_fog_on_the_screen_has_to_exist(make):
    mod = make("from mcforall import fx\nmod.effect('a', fx.haze('gas'))")
    assert any("no fog 'gas'" in i.cause for i in check(mod))


def test_a_flash_on_bedrock_is_a_sheet_of_light(make):
    """One in every pack that has a flash, and none in the others."""
    files = pack_files(make("from mcforall import fx\nmod.effect('a', fx.flash())"))
    sheet = json.loads(files["particles/screen_flash.particle.json"])["particle_effect"]
    assert sheet["description"]["identifier"] == "made:screen_flash" and sheet["description"]["basic_render_parameters"]["texture"] + ".png" in files
    assert "particles/screen_flash.particle.json" not in pack_files(make("from mcforall import fx\nmod.effect('a', fx.burst())"))


def test_colors_in_a_row_are_what_a_particle_goes_through():
    row, keys = fx.particles("glow", rate=1, color=["#ff0000", "#00ff00", "#0000ff"]), fx.particles("glow", rate=1, color={0: "#ff0000", 0.5: "#00ff00", 1: "#0000ff"})
    assert row.color == keys.color and len(fx.particles("glow", rate=1, color=("#ff0000", 0.5)).color) == 1
