"""Server tick-time (mspt) benchmarking for MCForAll entities in the lab."""
from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path
from typing import Any

from ..errors import McfaError
from . import lab, trial

BENCH_TAG = "mcfa_bench"
DEFAULT_BUDGET_MS = 50.0
WINDOW = 5.0            # seconds: the server only remembers its last 100 ticks
WARM = 4.0              # seconds before a measurement: they fall on the ground and begin to walk, and Java makes the code that they need quick
SURE = 0.3              # milliseconds that the pigs have to cost together before a comparison says anything
PIG = "minecraft:pig"   # what everybody knows as a creature that costs little


def parse_tick_query(answer: str) -> dict[str, Any]:
    """Parse the output of Minecraft's ``tick query`` console command.

    Returns ``avg_ms``, optional ``p50_ms``/``p95_ms``/``p99_ms``, and ``sample`` count.
    """
    avg = re.search(r"Average time per tick:\s*([\d.]+)\s*ms?", answer)
    result: dict[str, Any] = {"avg_ms": float(avg[1]) if avg else math.nan}
    for key, label in (("p50_ms", "P50"), ("p95_ms", "P95"), ("p99_ms", "P99")):
        match = re.search(rf"{label}:\s*([\d.]+)\s*ms?", answer)
        if match:
            result[key] = float(match[1])
    sample = re.search(r"Sample:\s*(\d+)", answer)
    if sample:
        result["sample"] = int(sample[1])
    return result


def measure_mspt(seconds: float = 10.0) -> dict[str, Any]:
    """Server milliseconds per tick over ``seconds``.

    ``tick query`` only knows the last 100 ticks, so this asks once per five seconds and takes the average. The
    percentiles are the worst of those windows, ``sample`` is the number of ticks. Under five seconds the answer still
    covers the 100 ticks before it.
    """
    if seconds <= 0:
        raise McfaError("lab bench", f"seconds must be positive, got {seconds}", "pass a positive --seconds value")
    count = max(1, round(seconds / WINDOW))
    windows = []
    for _ in range(count):
        time.sleep(seconds / count)
        windows.append(parse_tick_query(" ".join(lab.command("tick query"))))
    result = {"avg_ms": round(sum(w["avg_ms"] for w in windows) / count, 3)}
    for key in ("p50_ms", "p95_ms", "p99_ms"):
        found = [w[key] for w in windows if key in w]
        if found:
            result[key] = max(found)
    if any("sample" in w for w in windows):
        result["sample"] = sum(w.get("sample", 0) for w in windows)
    return result


def spawn_grid(count: int, *, spread: float = 6.0, y: float | None = None, z_offset: float = 6.0) -> list[tuple[float, float, float]]:
    """Compute centered, block-center (+0.5) spawn coordinates for ``count`` benchmark entities."""
    ground = lab.GROUND if y is None else y
    if count <= 0:
        return []
    cols = max(1, math.ceil(math.sqrt(count)))
    rows = math.ceil(count / cols)
    positions = []
    for i in range(count):
        col = i % cols
        row = i // cols
        x = (col - (cols - 1) / 2.0) * spread + 0.5
        z = (row - (rows - 1) / 2.0) * spread + z_offset + 0.5
        positions.append((round(x, 2), float(ground), round(z, 2)))
    return positions


def bench_entities(
    entity_type: str,
    count: int = 5,
    *,
    seconds: float = 10.0,
    fly: int = 0,
    spread: float = 6.0,
    budget_ms: float = DEFAULT_BUDGET_MS,
    keep: bool = False,
    tag: str = BENCH_TAG,
    out: Path | None = None,
    pigs: bool = True,
) -> dict[str, Any]:
    """Measure server mspt before and after spawning ``count`` instances of ``entity_type``.

    pigs: first do the same with as many pigs of the game. Milliseconds say more about the computer than about the creature; ``in_pigs`` is how many pigs one of them costs, which is
    about the same everywhere. Always kills spawned benchmark entities afterward unless ``keep=True``.
    """
    if count < 0:
        raise McfaError("lab bench", f"count cannot be negative, got {count}", "pass --count 0 or higher")
    if seconds <= 0:
        raise McfaError("lab bench", f"seconds must be positive, got {seconds}", "pass a positive --seconds value")
    if fly < 0:
        raise McfaError("lab bench", f"fly count cannot be negative, got {fly}", "pass --fly 0 or higher")
    if budget_ms <= 0:
        raise McfaError("lab bench", f"budget must be positive, got {budget_ms}", "pass a positive --budget value")

    lab.command(f"gamemode spectator {lab.VIEWER}", f"tp {lab.VIEWER} 0.5 -40 0.5")
    if lab.alive(lab.CLIENT):
        trial.clear()
    else:
        lab.command(f"execute positioned 0 {lab.GROUND} 0 run kill @e[type=!minecraft:player,distance=..64]")

    before = measure_mspt(seconds)
    positions = spawn_grid(count, spread=spread)
    pig_ms = None
    if pigs and positions and entity_type != PIG:
        try:
            lab.command(*(f'summon {PIG} {x} {y} {z} {{Tags:["{tag}"]}}' for x, y, z in positions))
            time.sleep(WARM)
            pig_ms = measure_mspt(seconds)["avg_ms"]
        finally:
            lab.command(f"tp @e[tag={tag},x=0,y=0,z=0,distance=..30000000] 0 -200 0", f"kill @e[tag={tag}]")
        time.sleep(1.5)                                # until the last of them is gone
    try:
        if positions:
            commands = [f'summon {entity_type} {x} {y} {z} {{Tags:["{tag}"]}}' for x, y, z in positions]
            answers = lab.command(*commands)
            lived = lab.command(f"execute if entity @e[tag={tag}]")[0]
            found = re.search(r"(?i)count: (\d+)", lived)
            there = int(found[1]) if found else int("passed" in lived.lower())
            if there != count:
                raise McfaError("lab bench", f"only {there} of {count} {entity_type} came into the world: {answers[-1] or 'no answer'}",
                                "check the name with `mcfa lab cmd \"mcfa list\"`, and restart the lab after a build")
        if fly > 0 and count > 0:
            lab.command(f"mcfa fly @e[tag={tag},limit={min(fly, count)}] up")
        time.sleep(WARM)
        after = measure_mspt(seconds)
    finally:
        if not keep and count > 0:
            try:
                # Move benchmark entities out of the arena before killing so death clips/explosions
                # do not linger in view of subsequent tests or films.
                lab.command(
                    f"execute in minecraft:overworld run tp @e[tag={tag},x=0,y=0,z=0,distance=..30000000] 0 -200 0",
                    f"kill @e[tag={tag}]",
                )
            except McfaError:
                pass

    before_ms = before["avg_ms"]
    after_ms = after["avg_ms"]
    valid = math.isfinite(before_ms) and math.isfinite(after_ms)
    delta_ms = round(after_ms - before_ms, 3) if valid else math.nan
    per_entity_ms = round(delta_ms / count, 3) if valid and count > 0 else 0.0 if valid else math.nan
    within_budget = valid and after_ms <= budget_ms
    pig_delta = pig_ms - before_ms if pig_ms is not None and valid else math.nan
    in_pigs = round(max(0.0, delta_ms) / pig_delta, 2) if pig_delta > SURE else None

    result: dict[str, Any] = {
        "entity": entity_type,
        "count": count,
        "seconds": seconds,
        "fly": min(fly, count),
        "before_ms": round(before_ms, 3) if math.isfinite(before_ms) else None,
        "after_ms": round(after_ms, 3) if math.isfinite(after_ms) else None,
        "delta_ms": delta_ms if math.isfinite(delta_ms) else None,
        "per_entity_ms": per_entity_ms if math.isfinite(per_entity_ms) else None,
        "in_pigs": in_pigs,
        "budget_ms": budget_ms,
        "within_budget": within_budget,
        "before": {k: v for k, v in before.items() if k != "avg_ms" or math.isfinite(v)},
        "after": {k: v for k, v in after.items() if k != "avg_ms" or math.isfinite(v)},
    }
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        result["path"] = str(out)
    return result


__all__ = ["BENCH_TAG", "DEFAULT_BUDGET_MS", "bench_entities", "measure_mspt", "parse_tick_query", "spawn_grid"]
