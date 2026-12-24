"""Status effects of your own: a curse, frostbite, a blessing. `mod.status("frostbite", picture, changes={"speed": -0.2}, does=[status.on("every", damage=1)])` makes one, with a picture and a time that
players see, and `inflict=("frostbite", 8)` gives it, wherever one of the game can be given: item.on, block.on, rule.on, behavior.melee and all others. The server does it, so players of Java and Bedrock get the same.
"""
from .behavior import Behavior, _deed, _shared, _something, _within
from .errors import McfaError

EVENTS = ("start", "every", "end", "hit", "struck")
PLACES = ("spot", "feet")
# What it can change: the names of the game, those before 1.21.3, how it counts, and the limits
CHANGES = {"speed": (("movement_speed",), "generic", "add_multiplied_base", -1, 10), "jump": (("jump_strength",), "generic", "add_multiplied_base", -1, 10),
           "damage": (("attack_damage",), "generic", "add_multiplied_base", -1, 10), "swings": (("attack_speed",), "generic", "add_multiplied_base", -0.9, 10),
           "health": (("max_health",), "generic", "add_value", -100, 1000), "armor": (("armor",), "generic", "add_value", -30, 30), "steady": (("knockback_resistance",), "generic", "add_value", -1, 1),
           "size": (("scale",), "generic", "add_multiplied_base", -0.9, 10), "gravity": (("gravity",), "generic", "add_multiplied_base", -1, 5),
           "falls": (("safe_fall_distance",), "generic", "add_value", -10, 1000), "mining": (("block_break_speed",), "player", "add_multiplied_base", -1, 100),
           "reach": (("block_interaction_range", "entity_interaction_range"), "player", "add_value", -4, 60)}


def on(event: str, to: "str | None" = None, effect=None, at: "str | None" = None, sound=None, damage: float = 0, heal: float = 0, burn: float = 0, inflict=(), push: float = 0, lift: float = 0, radius: float = 0,
       summon: "str | None" = None, count: int = 1, most: int = 8, run: "str | None" = None, every: float = 1, cooldown: float = 0, chance: float = 1.0, when: "str | None" = None, add=None, set=None, say=None,
       earn: "str | None" = None) -> Behavior:
    """When something happens to who has a status effect of `mod.status`, do something. That is a player or any creature.

    event: "start" (it begins), "every" (every `every` seconds while it lasts), "end" (it is over, or taken away), "hit" (who has it hurts somebody) or "struck" (somebody hurts who has it).
    to: who it is for: "self", who has it, or "aim", for "hit" whom they hurt and for "struck" who did it. Default: "aim" for "hit", for "struck" when it does not heal, and "self" for the rest. radius: everyone
    else within so many blocks around instead.

    What it does, all that you give: effect: a name or `fx...`; one with fx.fade or fx.shake is seen on the screen of a player. at: where that comes out: the "feet" of whom it is for, or the "spot", their middle.
    sound: a name or `sound...`. damage, heal: points, two for a heart; as many times that as the level is. burn: seconds on fire. inflict: another effect, `("slowness", 5, 2)`. push: blocks per second away from who
    has it, and for themselves where they look. lift: straight up. summon: `count` creatures there, while fewer than `most` are within 32 blocks. run: a command, as who has it, without output.

    chance and cooldown (seconds) decide whether it goes on. when, add, set: a condition on numbers of the player, their team or the server, and what changes in those. say: a line in the chat of the player.
    earn: an advancement for them. For a creature the numbers of a player are 0, and nothing is said or earned."""
    where = "status.on"
    if event not in EVENTS:
        raise McfaError(where, f"there is no event {event!r}", f"use {', '.join(EVENTS)}")
    if effect is None and to is not None and not isinstance(to, str):
        to, effect = None, to
    to = to or ("aim" if event == "hit" or event == "struck" and not heal else "self")
    if to not in ("self", "aim"):
        raise McfaError(where, f"to={to!r} is not known", 'use "self" or "aim"')
    if to == "aim" and event not in ("hit", "struck"):
        raise McfaError(where, f"on({event!r}) is about nobody else", 'use to="self", or a radius for everyone around')
    _something(where, f"on {event!r}", effect, sound, damage, heal, burn, inflict, push, lift, summon, run, add, set, say, earn, ways="effect, sound, damage, heal, burn, inflict, push, lift, summon, run, add, set, say or earn")
    at = at or "feet"
    if at not in PLACES:
        raise McfaError(where, f"at={at!r} is not known", f"use {', '.join(PLACES)}")
    for name, value, low, high in (("every", every, 0.05, 3600), ("cooldown", cooldown, 0, 3600), ("chance", chance, 0, 1)):
        _within(where, name, value, low, high)
    return _deed(where, "mcforall:status", {"event": event, "to": to, "every": every, "cooldown": cooldown, "chance": chance, **_shared(where, when, add, set, True, say, earn)},
                 effect, at, None, sound, damage, heal, burn, inflict, push, lift, None, 0, 0, summon, count, most, False, run, radius)
