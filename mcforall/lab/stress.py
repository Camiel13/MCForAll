"""Throws keys, commands, blows, getting off and logging out at a rideable creature, at random: `mcfa lab stress`.

Afterwards nothing may hang in the air, there is one creature in all worlds together, no place is NaN, and the logs are clean.
A step that cannot do its work is a FAIL, not a note: otherwise it passes without having tried anything. Nothing here may use
`data merge entity` on the creature while it runs: that loads it again, which resets the very states that can get stuck.
"""
from __future__ import annotations

import math
import random
import re
import time

from ..errors import McfaError
from . import lab, trial

FAILED = "FAILED: "
DIMENSIONS = ("overworld", "the_nether", "the_end")
ERROR_PATTERNS = (
    re.compile(r"\[MCForAll\].*\b(ERROR|FATAL|Exception|Error)\b", re.IGNORECASE),
    re.compile(r"\b(ERROR|FATAL)\b.*mcforall", re.IGNORECASE),
    re.compile(r"(Exception|Error)\b.*\b(mcforall\.runtime|CarriedMob|Flight|Ride|BedrockEffects|GeyserBridge)\b"),
    re.compile(r"\bat mcforall\.runtime\."),
)


def is_finite_pos(pos: list[float] | tuple[float, ...] | None) -> bool:
    """Return True only when pos has 3 finite numeric coordinates."""
    return (
        pos is not None
        and len(pos) >= 3
        and all(isinstance(v, (int, float)) and math.isfinite(v) for v in pos[:3])
    )


def find_mcforall_log_errors(text: str) -> list[str]:
    """Return lines mentioning MCForAll errors, fatals, or runtime stack traces."""
    hits: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if any(p.search(line) for p in ERROR_PATTERNS):
            hits.append(line)
    return hits


def is_riding(entity_type: str, view: dict | None = None) -> bool:
    v = view or lab.client_view()
    e = trial.find_entity(entity_type, v)
    return e is not None and v["player"]["vehicle"] == e["id"]


def is_gravity_restored(tag: str) -> tuple[bool, float, float]:
    """Return (restored, NoGravity, mcforall_flying). Minecraft omits false boolean NBT tags."""
    ng = trial.number(f"@e[tag={tag},limit=1]", "NoGravity")
    flying = trial.number(f"@e[tag={tag},limit=1]", "mcforall_flying")
    ng_off = math.isnan(ng) or ng == 0
    not_flying = math.isnan(flying) or flying == 0
    return (ng_off and not_flying), ng, flying


def _face(entity_type: str) -> None:
    """Stand where it can be reached and look at it. It walks around and pushes, so this may take a few tries."""
    for left in range(4, -1, -1):
        e = trial.find_entity(entity_type)
        if e:
            try:
                trial.look(e["x"] - e["width"] / 2 - 1.8, e["y"] + 1.62, e["z"], (e["x"], e["y"] + e["height"] * 0.5, e["z"]), floor=True)
                return
            except McfaError:
                if not left:
                    raise
        time.sleep(0.3)


def _land(me: str, tag: str) -> None:
    """With its own mind it may take off at any moment, so ask this before every try."""
    if trial.number(me, "mcforall_flying") == 1:
        trial.cmd(f"mcfa fly @e[tag={tag}] down")
        if not trial.until(lambda: is_gravity_restored(tag)[0], 30, 0.25):
            raise AssertionError(f"it did not land within 30 s: {trial.place(me)}")
        trial.wait_ticks(10)


def mount(entity_type: str, item: "str | None", tag: str = "t") -> dict:
    """Make it theirs with the item that it wants (if not yet done), and get on. In the air it has to land first, by itself."""
    me = f"@e[tag={tag},limit=1]"
    _land(me, tag)
    trial.wait_for_view(lambda v: trial.find_entity(entity_type, v) is not None, "entity in sight", 15)
    trial.cmd(f"gamemode survival {lab.VIEWER}", f"clear {lab.VIEWER}")
    if item and trial.number(me, "mcforall_saddled") != 1:
        trial.cmd(f"item replace entity {lab.VIEWER} weapon.mainhand with {item if ':' in item else 'minecraft:' + item}")
        for attempt in range(3):
            _land(me, tag)
            _face(entity_type)
            trial.click(3)
            if trial.until(lambda: trial.number(me, "mcforall_saddled") == 1, 3):
                break
        trial.cmd(f"clear {lab.VIEWER}")
        trial.wait_ticks(4)
    for attempt in range(4):                               # it may walk away between looking and clicking
        _land(me, tag)
        _face(entity_type)
        trial.click(3)
        if view := trial.until(lambda: (v := lab.client_view()) and is_riding(entity_type, v) and v, 3):
            return view
    raise AssertionError(f"four clicks did not mount it: {trial.find_entity(entity_type)}, viewer {lab.client_view()['player']}, aims at {lab.client_view()['aims_at']}")


def reconnect_client(jars: list) -> dict:
    """Restart the headless client so it reconnects cleanly to the running server."""
    lab._end(lab.CLIENT, 10)
    lab.start_client(jars, shipped=bool((lab.remembered() or {}).get("shipped")))
    return trial.wait_for_view(lambda v: "player" in v and is_finite_pos((v["player"]["x"], v["player"]["y"], v["player"]["z"])),
                               "viewer reconnected", 30)


def check_invariants(t: trial.Trial, entity_type: str, tag: str, label: str, *, allow_zero: bool = False) -> None:
    """Check finite coordinates and dimension entity uniqueness during the run."""
    counts = trial.count_all_dimensions(entity_type, DIMENSIONS)
    total = sum(counts.values())
    if allow_zero:
        t.check(f"{label}: no duplicates across dimensions", total <= 1, str(counts))
    else:
        t.check(f"{label}: exactly one entity across dimensions", total == 1, str(counts))

    if total > 0 and counts.get("overworld", 0) > 0:
        pos = trial.place(f"@e[tag={tag},limit=1]")
        t.check(f"{label}: entity position is finite", is_finite_pos(pos), str(pos))
        if is_finite_pos(pos):
            t.check(f"{label}: entity Y within world bounds", -80 <= pos[1] <= 340, f"y={pos[1]:.2f}")

    view = lab.client_view()
    p = view.get("player", {})
    ppos = (p.get("x"), p.get("y"), p.get("z"))
    t.check(f"{label}: player position is finite", is_finite_pos(ppos), str(ppos))


def safe_step(name: str, fn) -> str:
    """Run a step and go on after a failure, to see what it does to the steps after it; run counts it."""
    try:
        fn()
        return f"ran {name}"
    except Exception as exc:
        return f"{FAILED}{name} raised {type(exc).__name__}: {exc}"


def heal_and_protect(tag: str) -> None:
    trial.cmd(
        f"effect give {lab.VIEWER} minecraft:resistance infinite 4 true",
        f"effect give {lab.VIEWER} minecraft:regeneration infinite 4 true",
        f"effect give {lab.VIEWER} minecraft:fire_resistance infinite 0 true",
        f"data merge entity @e[tag={tag},limit=1] {{Health:1024f}}",            # as much as it can have: a potion does nothing to a thing
    )


@trial.no_craters()
def run(entity_type: str, clips: list, jars: list, item: "str | None" = "saddle", flies: bool = True, seconds: float = 60, seed: int = 1, max_air_seconds: float = 60, tag: str = "t") -> trial.Trial:
    """clips: names to play. jars: what the client needs to join again. item, flies: as in its behavior ride(item=...) and fly(...). The same seed gives the same steps."""
    rng = random.Random(seed)
    t = trial.Trial(f"stress({entity_type}, seed={seed})")
    t.section(f"setup: {entity_type} for {seconds:.0f}s (seed={seed})")
    trial.setup_viewer(attack_damage=10.0, attack_speed=20.0)
    trial.fresh_entity(entity_type, ai=True, rotation=-90, tag=tag, require_parts=False)
    heal_and_protect(tag)
    mount(entity_type, item, tag)
    check_invariants(t, entity_type, tag, "initial")

    # Track server/client log offsets before the stress window so pre-existing unrelated noise is visible separately
    log_paths = {
        "server": lab.home() / lab.LOGS[lab.SERVER],
        "client": lab.home() / lab.LOGS[lab.CLIENT],
    }
    log_offsets = {
        name: (path.stat().st_size if path.is_file() else 0)
        for name, path in log_paths.items()
    }

    t.section("randomized stress actions")
    deadline = time.monotonic() + seconds
    step_num = 0
    done: dict[str, int] = {}
    while time.monotonic() < deadline:
        step_num += 1
        weights = {"move": 22, "flight_keys": 18, "mcfa_cmd": 18, "dismount_ground": 8, "dismount_air": 8, "dismount_landing": 8,
                   "dismount_takeoff": 6, "hit": 8, "disconnect": 4}
        if not flies:
            weights = {k: v for k, v in weights.items() if k not in ("dismount_air", "dismount_landing", "dismount_takeoff")}
        choice = rng.choices(list(weights), list(weights.values()))[0]
        label = f"step {step_num} ({choice})"
        mounted = is_riding(entity_type)

        if choice == "move":
            key = rng.choice(["w", "a", "s", "d"])
            dur = rng.uniform(0.3, 1.4)
            yaw = rng.uniform(-180, 180)
            pitch = rng.uniform(-40, 40)
            detail = safe_step(choice, lambda: (trial.cmd(f"rotate {lab.VIEWER} {yaw:.1f} {pitch:.1f}"), trial.hold(key, dur)))
        elif choice == "flight_keys":
            key = rng.choice(["space", "s"])
            dur = rng.uniform(0.4, 2.0)
            detail = safe_step(choice, lambda: trial.hold(key, dur))
        elif choice == "mcfa_cmd":
            sub = rng.choice(["fly_up", "fly_down", "go", "play", "pose_clear"] if flies else ["go", "play", "pose_clear"])
            if sub == "fly_up":
                detail = safe_step(sub, lambda: trial.cmd(f"mcfa fly @e[tag={tag}] up"))
            elif sub == "fly_down":
                detail = safe_step(sub, lambda: trial.cmd(f"mcfa fly @e[tag={tag}] down"))
            elif sub == "go":
                gx = rng.randint(-18, 18)
                gy = rng.randint(lab.GROUND, lab.GROUND + 16)
                gz = rng.randint(-18, 18)
                detail = safe_step(sub, lambda: trial.cmd(f"mcfa go @e[tag={tag}] {gx} {gy} {gz}"))
            elif sub == "play":
                clip = rng.choice(clips)
                detail = safe_step(f"play {clip}", lambda: trial.cmd(f"mcfa play @e[tag={tag}] {clip}"))
            else:
                clip = rng.choice(clips)
                idle_clip = "idle" if "idle" in clips else clips[0]
                detail = safe_step(f"pose {clip}", lambda: (trial.cmd(f"mcfa pose @e[tag={tag}] {clip} 0.4"), time.sleep(0.3), trial.cmd(f"mcfa play @e[tag={tag}] {idle_clip}")))
        elif choice == "dismount_ground":
            def _do():
                if not mounted:
                    mount(entity_type, item, tag)
                if flies:
                    trial.cmd(f"mcfa fly @e[tag={tag}] down")
                trial.until(lambda: (p := trial.place(f"@e[tag={tag},limit=1]")) and abs(p[1] - lab.GROUND) < 0.2, 6)
                trial.hold("shift", 0.3)
                trial.wait_ticks(4)
                mount(entity_type, item, tag)
            detail = safe_step(choice, _do)
        elif choice == "dismount_air":
            def _do():
                if not mounted:
                    mount(entity_type, item, tag)
                trial.hold("space", 1.8)
                trial.hold("shift", 0.3)
                trial.wait_for_view(lambda v: v["player"]["vehicle"] is None, "viewer dismounted in air", 4)
                slow = "slow_falling" in trial.cmd(f"data get entity {lab.VIEWER} active_effects")[0]
                t.check(f"{label}: mid-air dismount grants slow falling", slow)
                trial.until(lambda: trial.passed(f"execute if entity @a[name={lab.VIEWER},nbt={{OnGround:1b}}]"), 10)
            detail = safe_step(choice, _do)
        elif choice == "dismount_landing":
            def _do():
                if not mounted:
                    mount(entity_type, item, tag)
                trial.hold("space", 1.8)
                trial.wait_ticks(6)
                trial.cmd(f"mcfa fly @e[tag={tag}] down")
                time.sleep(0.25)
                trial.hold("shift", 0.3)
                down = trial.until(lambda: (p := trial.place(f"@e[tag={tag},limit=1]")) and is_finite_pos(p) and abs(p[1] - lab.GROUND) < 0.2, 20)
                t.check(f"{label}: entity finishes landing after dismount", bool(down))
            detail = safe_step(choice, _do)
        elif choice == "dismount_takeoff":
            def _do():
                if not mounted:
                    mount(entity_type, item, tag)
                trial.hold("space", 0.25)
                trial.hold("shift", 0.25)
                trial.wait_ticks(10)
            detail = safe_step(choice, _do)
        elif choice == "hit":
            def _do():
                trial.click(1)
                if rng.random() < 0.5:
                    trial.cmd(f"damage @e[tag={tag},limit=1] 4 minecraft:generic")
                heal_and_protect(tag)
            detail = safe_step(choice, _do)
        else:  # disconnect/reconnect
            def _do():
                was_mounted = is_riding(entity_type)
                trial.cmd(f"kick {lab.VIEWER}")
                time.sleep(2.0)
                counts_away = trial.count_all_dimensions(entity_type, DIMENSIONS)
                expected_away = 0 if was_mounted else 1
                t.check(f"{label}: count while disconnected", sum(counts_away.values()) == expected_away, f"was_mounted={was_mounted}, counts={counts_away}")
                reconnect_client(jars)
                trial.wait_ticks(10)
                counts_back = trial.count_all_dimensions(entity_type, DIMENSIONS)
                t.check(f"{label}: exactly one entity after reconnect", sum(counts_back.values()) == 1, str(counts_back))
            detail = safe_step(choice, _do)

        print(f"     {label}: {detail}", flush=True)
        done[choice] = done.get(choice, 0) + 1
        if detail.startswith(FAILED):
            t.check(f"{label}: does its work", False, detail.removeprefix(FAILED))
        heal_and_protect(tag)
        if step_num % 4 == 0:
            check_invariants(t, entity_type, tag, label)

    print(f"     steps: {', '.join(f'{k} {n}' for k, n in sorted(done.items()))}", flush=True)
    t.section("post-stress recovery assertions")
    # Dismount and step away so the creature is unridden and untargeted
    if is_riding(entity_type):
        trial.hold("shift", 0.3)
        trial.wait_for_view(lambda v: v["player"]["vehicle"] is None, "final dismount", 5)
    trial.cmd(f"gamemode spectator {lab.VIEWER}", f"tp {lab.VIEWER} 0 {lab.GROUND + 6} -12")
    trial.wait_ticks(10)

    # Command a landing, so that a creature that roams by itself (wander(fly=...)) does not take off again mid-check
    trial.clear_barriers()
    if flies:
        trial.cmd(f"mcfa fly @e[tag={tag}] down")

    # Assert entity settles to ground within max_air_seconds (no stuck airborne state)
    grounded = trial.until(
        lambda: (
            (p := trial.place(f"@e[tag={tag},limit=1]"))
            and is_finite_pos(p)
            and (abs(p[1] - lab.GROUND) < 0.2 or trial.number(f"@e[tag={tag},limit=1]", "OnGround") == 1)
            and is_gravity_restored(tag)[0]
        ),
        max_air_seconds,
        step=0.5,
    )
    final_pos = trial.place(f"@e[tag={tag},limit=1]")
    _, final_nograv, final_flying = is_gravity_restored(tag)
    t.check(
        f"entity grounded with gravity restored within {max_air_seconds:.0f}s",
        bool(grounded),
        f"pos={final_pos}, NoGravity={final_nograv}, mcforall_flying={final_flying}",
    )

    check_invariants(t, entity_type, tag, "final")

    # Assert zero MCForAll errors in server and client logs during the stress run
    for name, path in log_paths.items():
        if not path.is_file():
            t.check(f"{name} log readable", False, f"missing {path}")
            continue
        raw = path.read_bytes()[log_offsets[name]:].decode("utf-8", errors="replace")
        errors = find_mcforall_log_errors(raw)
        t.check(f"zero MCForAll errors in {name} log", not errors, "; ".join(errors[:3]))

    return t
