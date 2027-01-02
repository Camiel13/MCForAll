"""A project on disk: mcfa.toml plus content/*.py, loaded into a Mod."""
import re
import sys
import tomllib
import types
from contextlib import contextmanager
from copy import copy
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from . import kept, paths
from .describe import advice, near
from .errors import McfaError, Mistakes
from .model.ir import Detail, Entity, Look

MOVES = ("idle", "walk", "run", "fly", "glide", "hover", "narrow", "plunge", "swim", "float")

_active: list["Mod"] = []


@dataclass
class SoundEntry:
    """Variants of one sound, of which the game picks one each time. distance: how far it carries, in blocks. subtitle: per language.
    far: up to where something of it is heard, or 0. vary: how much higher or lower it may be."""
    variants: list
    distance: int
    volume: float
    subtitle: dict
    far: int = 0
    vary: float = 0.0


@dataclass
class About:
    """What the mod says about itself, from mcfa.toml. icon: a .png, the name of an entity, or None for its first one."""
    description: str = ""
    authors: tuple = ()
    license: "str | None" = None
    homepage: "str | None" = None
    source: "str | None" = None
    issues: "str | None" = None
    icon: "str | None" = None


# What [project] in mcfa.toml may hold, with the kinds that are allowed
KEYS = {"id": str, "name": str, "version": str, "minecraft": (str, list), "bundle": bool, "detail": str, "description": str, "authors": (str, list), "license": str,
        "homepage": str, "source": str, "issues": str, "icon": str}


@dataclass
class Fog:
    """How the air looks inside a zone. start, end: blocks from the eye where the fog begins and where it hides all."""
    color: str
    start: float
    end: float
    blend: float
    mist: "str | None"


class Mod:
    """Everything one mod contains. Content files use the ready-made `mod` object."""

    def __init__(self, id: str, name: str, version: str, detail: Detail = Detail.STANDARD, root: Path | None = None):
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", id):
            raise McfaError("mcfa.toml", f"id {id!r} is not allowed", "use 2 to 64 lowercase letters, digits and _, starting with a letter")
        if id in ("minecraft", "mcforall"):
            raise McfaError("mcfa.toml", f"id {id!r} is taken", "choose another id")
        if not re.fullmatch(r"\d+\.\d+\.\d+([-+][0-9A-Za-z.+-]+)?", version):
            raise McfaError("mcfa.toml", f"version {version!r} is not allowed", 'use three numbers, for example "0.1.0"')
        self.id, self.name, self.version, self.detail, self.root = id, name, version, detail, root
        self.about = About()
        self.minecraft = paths.PINNED["default"]
        self.versions = [self.minecraft]               # all that the project is for
        self.chooses = False                           # its content asked which version it is for, so it may differ
        self.bundle = True                             # `mcfa build` puts Fabric API, Geyser and so on inside
        self.entities: dict[str, Entity] = {}
        self._models: dict[int, dict] = {}             # each model that was used -> what it held then
        self.items: dict = {}
        self.structures: dict = {}
        self.blocks: dict = {}
        self.effects: dict = {}
        self.sounds: dict[str, SoundEntry] = {}
        self._given: dict[int, tuple] = {}             # an effect or sound that was given as it is -> (its name, itself), so it is there once
        self.fogs: dict[str, Fog] = {}
        self.sky_grain: "float | None" = None
        self.all_rules: list = []                      # what rules() was given, in that order
        self.advancements: dict = {}
        self.statuses: dict = {}
        self.from_outside: set[str] = set()            # see outside()
        self.menus: dict = {}
        self.pieces: dict = {}
        self.enchantments: dict = {}
        self.recipes: list = []                        # (what comes out, its recipe), of recipe()
        self.found: list = []                          # what loot() and trades() were given
        self.stalls: list = []
        self.boards: list = []                         # the boards and bars among it
        self.inner: set[str] = set()                   # effects that belong to something else, such as the halo of a light
        self.inner_sounds: set[str] = set()

    def cache(self, name: str) -> "Path | None":
        """A folder for results that are slow to make again."""
        return self.root / ".mcfa" / name if self.root else None

    def sound(self, name: str, *variants, distance: int = 32, volume: float = 1.0, far: int = 0, vary: float = 0.0, subtitle=None) -> str:
        """Add a sound, made with `sound.voice(...)`, `sound.hit(...)` and others or read with `sound.from_file`. With more variants, also in a list, the game
        picks one each time. distance: how far it carries in blocks. volume: 0 to 1. far: how many blocks away something of it is still heard, duller and a moment
        later, as thunder and cannons are: `distance=48, far=200`. vary: how much higher or lower it may be each time, 0.1 is a tenth. subtitle: the text for players on Java who
        turned subtitles on, "Dragon roars", or one per language as for `title` of an entity (default: its name). Returns the
        name, to use in clips, effects, voices and `behavior.on`. `mcfa preview --sound <name>` draws it."""
        from .sound import Sound
        where = f"sound {name!r}"
        self._name(where, name, self.sounds)
        variants = [v for one in variants for v in (one if isinstance(one, (list, tuple)) else (one,))]
        if not variants or not all(isinstance(v, Sound) for v in variants):
            raise McfaError(where, "it needs at least one sound", 'write for example mod.sound("roar", sound.roar())')
        if not 1 <= distance <= 256 or not 0 < volume <= 1:
            raise McfaError(where, f"distance={distance}, volume={volume} is not possible", "use a distance of 1 to 256 blocks, and a volume above 0, up to 1")
        if far and not distance < far <= 512 or not 0 <= vary <= 0.5:
            raise McfaError(where, f"far={far}, vary={vary} is not possible", "far is more than distance and at most 512 blocks, and vary is 0 to 0.5")
        self.sounds[name] = SoundEntry(list(variants), int(distance), float(volume), _title(where, name, subtitle, "subtitle"), int(far), float(vary))
        return name

    def heard(self) -> dict:
        """All sounds that are shipped: those with `far` have another one, `<name>_far`, for who is far away. A mod may add that one itself."""
        out = {}
        for name, s in self.sounds.items():
            out.setdefault(name, s)
            if s.far:
                own = self.sounds.get(f"{name}_far")
                out[f"{name}_far"] = replace(own, distance=s.far) if own else replace(s, variants=[v.far((s.distance + s.far) / 2) for v in s.variants[:2]], distance=s.far, far=0)
        return out

    def effect(self, name: str, effect) -> str:
        """Add an effect, such as `fx.explosion(...)` or your own `fx.Effect([...])`. Plays with `/mcfa effect <mod id>:<name>`,
        from a clip with `clip.effect(name, locator)`, or from Java with `Effects.play`. Returns the name."""
        from .fx import Effect
        where = f"effect {name!r}"
        self._name(where, name, self.effects)
        if not isinstance(effect, Effect):
            raise McfaError(where, f"{effect!r} is not an effect", "use fx.explosion(...), fx.fire_breath(...) or fx.Effect([...])")
        self.effects[name] = replace(effect, sounds=[(at, self._inner_sound(where, f"{name}_sound_{i}", s), *how) for i, (at, s, *how) in enumerate(effect.sounds)])
        return name

    def fog(self, name: str, color: str = "#aab4bb", start: float = 0.0, end: float = 24.0, blend: float = 1.5, mist=None) -> str:
        """Add a kind of fog for zones. Put it in the world with `/mcfa fog place <zone name> <mod id>:<name> <from> <to>`, or
        around a creature with `effects=[fx.fog_around(name, radius=12)]`. Whoever is inside sees it.

        color: of the air and the sky. start, end: blocks from the eye where the fog begins, and where you see nothing else.
        blend: seconds to change when you walk in or out. mist: an effect such as `fx.mist()` that drifts over the floor of
        the zone. Returns the name.
        """
        from .fx.effect import _rgba
        where = f"fog {name!r}"
        self._name(where, name, self.fogs)
        _rgba(where, color)
        if not 0 <= start < end:
            raise McfaError(where, f"start {start} and end {end} are not possible", "start has to be 0 or more, and end further away")
        if not 0 <= blend <= 20:
            raise McfaError(where, f"blend {blend} is not possible", "use 0 to 20 seconds")
        if mist is not None and not isinstance(mist, str):
            mist = self._inner_effect(f"{name}_mist", mist)
        self.fogs[name] = Fog(color, float(start), float(end), float(blend), mist)
        return name

    def end_sky(self, grain: float = 0.0) -> None:
        """How much is left of the grain in the sky of the End on Bedrock, from 0, a smooth sky, to 1, as it is. A fog gives that sky its color there, but the picture of the game stays on it; on Java a fog covers
        it, and during the fight with the dragon there is no sky at all. Bedrock cannot change this while somebody plays: it is so in all of the End, also after a fight or outside of a fog.
        """
        if isinstance(grain, bool) or not isinstance(grain, (int, float)) or not 0 <= grain <= 1:
            raise McfaError("end_sky", f"grain={grain!r} is not possible", "use 0, for a smooth sky, to 1")
        self.sky_grain = float(grain)

    def music(self, name: str, *tracks, title=None, when: "str | None" = None, time: "str | None" = None, dimension=(), biome=(), structure=(), area=None, always: bool = False, volume: float = 0.5,
              fade: float = 2, pause: float = 0) -> str:
        """Add music of a place, a time of day or a moment: `mod.music("mines", sound.song(...), structure="mine")`. For who hears it the music of the game is still.

        tracks: `sound.song(...)`, other sounds, or `sound.from_file("music/theme.ogg")`, which may have two channels. More than one play one after another; none is silence, where the music of the game stops too.
        When it plays, and with more than one of these all of them have to fit: dimension, biome, structure and area as in rule.on; time: "day" or "night"; when: numbers, `when="score.playing==1"`. always: everywhere, when nothing
        above it in the content files fits: of all music that fits, the first one plays. Without any of these it only plays where something asks for it: `behavior.music` for a fight, `mod.item(..., disc=name)`, or `/mcfa music <mod id>:<name>`.
        volume: 0 to 1. fade: seconds in which it comes up, and goes over into other music. pause: seconds of silence before the next track, or before it begins again. title: what a jukebox says, a text or one per language.

        Bedrock players and Java players without the mod hear it too, but it begins and ends at once, without fade. Returns the name."""
        from .model.ir import Music
        from .rule import _corners
        from .behavior import _names, _shared
        from .sound import Sound
        where = f"music {name!r}"
        self._name(where, name, self.pieces)
        tracks = [t for one in tracks for t in (one if isinstance(one, (list, tuple)) else (one,))]
        if not all(isinstance(t, Sound) for t in tracks):
            raise McfaError(where, "a track is a sound", 'write for example mod.music("mines", sound.song(0.25, ("bell", "c5 e5 g5 e5")), structure="mine")')
        if time not in (None, "day", "night"):
            raise McfaError(where, f"time={time!r} is not known", 'use "day" or "night"')
        if not 0 < volume <= 1 or not 0 <= fade <= 30 or not 0 <= pause <= 3600:
            raise McfaError(where, f"volume={volume}, fade={fade}, pause={pause} is not possible", "use a volume above 0 and up to 1, a fade of 0 to 30 seconds and a pause of 0 to 3600")
        places = {"dimension": _names(where, dimension), "biome": _names(where, biome), "structure": _names(where, structure, own=True), "area": None if area is None else _corners(where, area)}
        if area is not None:
            places["dimension"] = places["dimension"] or ["minecraft:overworld"]
        self.pieces[name] = Music(name, _title(where, name, title), tracks, places, _shared(where, when, None, None, True)["when"], time, bool(always), float(volume), float(fade), float(pause))
        return name

    def advancement(self, name: str, title, text, icon: str, when: "str | None" = None, parent: "str | None" = None, frame: str = "task", hidden: bool = False, quiet: bool = False,
                    background: str = "stone") -> str:
        """Add an advancement. Players find it on the page of advancements (L), with a line from the one before it, and get a message when they earn it.

        title, text: its name and what somebody has to do, a text or one per language. icon: an item or a block of this mod or of the game, or a creature of this mod.
        when: what has to be true of a player, with numbers such as `rule.on(add=...)` changes: `when="score.trolls>=10"`; up to 100, players see 3/10. Without it, somebody gets it by `earn="its_name"`
        in rule.on, behavior.on, behavior.choice, item.on or block.on: `rule.on("kill", of="troll", earn="troll_slayer")`.
        parent: the one before it, of this mod or of the game ("story/mine_diamond"). Without a parent it is the first of a page of its own, and everybody has it from the start when nothing else gives it.
        frame: "task", "goal" (round) or "challenge" (spiked, with a sound and in purple). hidden: nobody sees it before they have it. quiet: no message, for nobody. background: of a page, a block of the game.

        On Bedrock a player gets the message at the top of the screen with its title, and `/geyser advancements` shows the pages as lists, without pictures. Returns the name."""
        from .behavior import _shared, _words
        from .model.ir import Advancement
        where = f"advancement {name!r}"
        self._name(where, name, self.advancements)
        if frame not in ("task", "goal", "challenge"):
            raise McfaError(where, f"frame={frame!r} is not known", "use task, goal or challenge")
        if not isinstance(icon, str):
            raise McfaError(where, f"icon={icon!r} is not a name", 'use an item, such as "diamond", or an item or creature of this mod')
        self.advancements[name] = Advancement(name, _words(where, "title", title, 60), _words(where, "text", text, 200), icon, _shared(where, when, None, None, True)["when"], parent, frame, bool(hidden), bool(quiet), background)
        return name

    def recipe(self, gives: str, *ways) -> None:
        """Add recipes for something that is not of this mod, or one more for what is: `mod.recipe("leather", item.cooked("rotten_flesh", at="smoker"))`. Bedrock players get it as each of the ways says.

        gives: what comes out, an item or block of the game or of this mod. ways: one or more of `item.recipe`, `item.cooked`, `item.cut` and `item.smithed`; for an item of your own they can go in its `recipe=`. Recipes that the game has stay."""
        from .behavior import _names
        from .item import _recipes
        if not isinstance(gives, str) or gives[:1] == "#" or not ways:
            raise McfaError("recipe", f"{gives!r} with {ways!r} is not possible", 'use mod.recipe("leather", item.cooked("rotten_flesh", at="smoker"))')
        self.recipes += [(_names("recipe", gives, own=True)[0], w) for w in _recipes("recipe", ways)]

    def _made(self) -> list:
        """Every recipe as (its name, what comes out, the recipe). Not for content files."""
        out = [(n if i == 0 else f"{n}_{i + 1}", n, r) for n, it in self.items.items() for i, r in enumerate(it.recipe)]
        return out + [(f"more_{i + 1}_{gives.rpartition(':')[2]}", gives, r) for i, (gives, r) in enumerate(self.recipes)]

    def loot(self, where, *drops, instead: "bool | None" = None) -> None:
        """Put something in loot that the game already has: `mod.loot("chests/simple_dungeon", behavior.drop("gem", (1, 3), chance=0.4))`. For Bedrock players too.

        where: one table or a list: "chests/...", "entities/zombie", "blocks/short_grass", "gameplay/fishing"; `mcfa names dungeon` finds them. drops: names, or `behavior.drop(...)` with a chance each; `looting` counts for creatures.
        instead: one of them comes in the place of what the game would give, by its chance, and otherwise what the game has. Default: that is so for "gameplay/...", where somebody gets one thing at a time, and everywhere else it comes beside it.
        Chests that were opened before stay as they are."""
        from .behavior import _names, drop
        from .model.ir import Drop, Found
        tables = _names("loot", where)
        what = [drop(d) if isinstance(d, str) else d for d in drops]
        if not tables or not what or not all(isinstance(d, Drop) for d in what):
            raise McfaError("loot", f"{where!r} with {drops!r} is not possible", 'use mod.loot("chests/simple_dungeon", behavior.drop("gem", (1, 3), chance=0.4))')
        if instead is None and len({t.removeprefix("minecraft:").startswith("gameplay/") for t in tables}) > 1:
            raise McfaError("loot", 'some of these are "gameplay/..." and some are not', "say instead=True or instead=False, or call it twice")
        instead = tables[0].removeprefix("minecraft:").startswith("gameplay/") if instead is None else bool(instead)
        if instead and sum(d.chance for d in what) > 1.0001:
            raise McfaError("loot", f"only one of them comes in the place of what is there, and their chances are {sum(d.chance for d in what):g} together", "stay at 1 or less together")
        self.found.append(Found(tables, what, instead))

    def trades(self, who, *offers, level: int = 1, chance: float = 1.0) -> None:
        """Let villagers of the game sell or buy something more: `mod.trades("farmer", behavior.offer(("emerald", 3), "gem"), level=2)`. For Bedrock players too.

        who: a profession or a list, such as "farmer" and "librarian", or "wandering_trader". offers: `behavior.offer(cost, gives, also, most)`; without `most`, 12 times before the villager has to work again.
        level: 1 (novice) to 5 (master): it is there from the moment that a villager reaches that level, beside what the game chooses, so who has that level already does not get it. The wandering trader has no levels.
        chance: of each offer, for each villager, 0 to 1. For a creature of your own: `behavior.trade`."""
        from .behavior import Behavior, _names
        from .model.ir import Stall
        whom = _names("trades", who)
        if not whom or not offers or not all(isinstance(o, Behavior) and o.type == "mcforall:offer" for o in offers):
            raise McfaError("trades", f"{who!r} with {offers!r} is not possible", 'use mod.trades("farmer", behavior.offer(("emerald", 3), "gem"))')
        if level not in (1, 2, 3, 4, 5) or not 0 < chance <= 1:
            raise McfaError("trades", f"level={level!r}, chance={chance!r} is not possible", "use a level of 1 to 5, and a chance above 0 and up to 1")
        self.stalls.append(Stall(whom, list(offers), int(level), float(chance)))

    def rules(self, *rules) -> None:
        """Add what happens without a creature, item or block of the mod: a player joins, kills, gets, breaks or enters something, it becomes night, a number is reached.

        rules: one or more of `rule.on(...)`, `rule.board(...)` and `rule.bar(...)`, which show players a list or a bar with numbers: `mod.rules(rule.on("join", first=True, drop="guide"), rule.on("kill", of="zombie", add="score.kills"))`. It may be called more than once."""
        for one in rules:
            for b in one if isinstance(one, (list, tuple)) else [one]:
                if getattr(b, "type", None) in ("mcforall:board", "mcforall:bar"):
                    self.boards.append(b)
                    continue
                if getattr(b, "type", None) != "mcforall:rule":
                    raise McfaError("rules", f"{getattr(b, 'type', b)!r} is not possible there", 'use rule.on("join", ...), rule.board(...) or rule.bar(...)')
                if b.params["event"] == "clicked":
                    raise McfaError("rules", 'on("clicked") is for a button', 'put it in one: mod.menu("shop", menu.button(4, 1, "diamond", "Buy", rule.on("clicked", ...)))')
                self.all_rules.append(self._behavior("rule", f"{b.params['event']}_{len(self.all_rules)}", b, "rule"))

    def _deeds(self) -> list:
        """Everything that something in this mod does: what creatures, items and blocks have and the rules, with the steps of an attack and the answers of a conversation. Not for content files."""
        from .behavior import Behavior
        all_ = [*(b for e in self.entities.values() for b in e.behavior), *(b for i in self.items.values() for b in i.does), *(b for k in self.blocks.values() for b in k.does), *(b for s in self.statuses.values() for b in s.does), *(b for e in self.enchantments.values() for b in e.does), *self.all_rules, *self.boards, *(b for m in self.menus.values() for p in m.parts for b in p.does),
                *(Behavior("mcforall:playing", {"when": m.when}) for m in self.pieces.values() if m.when), *(Behavior("mcforall:part", {"title": p.title, "lore": p.lore, "when": p.when, "value": p.value, "most": p.most}) for m in self.menus.values() for p in m.parts if p.kind != "slot")]
        return [p for b in all_ if hasattr(b, "parts") for p in b.parts()]

    @staticmethod
    def _name(where, name, taken):
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
            raise McfaError(where, "the name is not allowed", "use lowercase letters, digits and _")
        if name in taken:
            raise McfaError(where, "it exists twice", "give every one its own name")

    def _used(self, where: str, model, clips: bool = False) -> None:
        """The mod holds a copy of the model as it is now. What comes after this gets lost, and `_late` tells it."""
        if hasattr(model, "_so_far"):
            bones, moves = model._so_far()
            self._models.setdefault(id(model), {"model": model}).update({"bone": (where, bones)} | ({"clip": (where, moves)} if clips else {}))

    def _late(self) -> "list[tuple[str, str, list[str]]]":
        """(where a model was used for the last time, "bone" or "clip", the names of those that were made or changed after it)."""
        out = []
        for used in self._models.values():
            for what, now in zip(("bone", "clip"), used["model"]._so_far()):
                where, then = used.get(what, (None, now))
                if names := [n for n, v in now.items() if then.get(n) != v]:
                    out.append((where, what, names))
        return out

    def entity(self, name: str, model, width: float = 0.9, height: float = 0.9, health: "float | None" = None, speed: float = 0.25,
               default_clip: str | None = None, seats=(), moves: dict | None = None, look=None, behavior=(), hitboxes=(),
               on_death=None, effects=(), title=None, voice=None, drops=(), xp: int = 0, wild=None, attributes=None, takes=None, alive: "bool | None" = None, variants=None, sizes=(1, 1), flinch: "float | None" = None, sways=None, weight: float = 1.0,
               replaces: "str | None" = None) -> Entity:
        """Add an entity that players can summon as `<mod id>:<name>`: a creature, or a thing such as a chair, a cart or a rock.

        alive: True is a creature. False is a thing: a blow does not turn it red or make it cry out, it does not push anybody and nobody pushes it, nothing poisons, freezes
        or hunts it, and it does not walk around. Leave it out and the tool looks: something with a clip that walks, a hurt or death clip, a voice, or a behavior such as wander, hunt,
        fly or boss is a creature, and the rest is a thing. health: 20 for a creature. A thing cannot be broken unless you give it a number; it then falls apart with `on_death` and
        leaves its `drops`.

        width, height: hitbox in blocks. speed: walking speed (0.25 is a pig). default_clip: plays when nothing else does
        (default: the clip for "idle", or the first looping one). seats: names of locators where passengers sit, or of bones: then on top of their boxes; effects
        and behaviors that ask for a locator take the middle of a bone. moves: clips for "idle", "walk", "run" (as soon as it
        goes much faster than it walks), "fly", "glide" (in the air with its wings still: on its way down, and in turns with beats), "hover", "narrow" (in the air, between two walls where its wings do not fit: folded), "plunge" (it died in the air and comes down), "swim" and "float" (default: the looping clips with those names). look: bones that turn the head towards a target,
        from neck to head, such as `[*neck, head]`. behavior: list from mcforall.behavior, such as `[wander(), melee("bite")]`
        (default: walking around). hitboxes: `behavior.hitbox(...)` for parts such as the head. on_death: an effect (a name
        or fx.explosion(...)) when it is gone. effects: lights, effects and fog that it always has, such as
        `[fx.light("lantern"), fx.loop("steam", "vent"), fx.fog_around("smoke")]`; an effect alone comes out of its body. fx.lively(ring, turn=30) in it lets a part of the model move by itself. Clips called "hurt" and "death" play by themselves.

        Its place in the world: title: its name for players, or one per language, `{"en_us": "Fire fox", "nl_nl": "Vuurvos"}`. voice:
        `behavior.voice(...)`. drops: a list of `behavior.drop(...)` or names of items. xp: experience for who kills it. wild:
        `behavior.wild(...)` to let it appear by itself. attributes: numbers of the game such as `{"armor": 8, "knockback_resistance": 1}`.
        takes: what damage counts for, `{"fire": 0, "projectile": 0.5, "freezing": 2}`; also "explosion", "fall", "drowning", "lightning", or
        an id such as "minecraft:cactus".

        variants: other ways that it can look, by name: `{"black": wolf("#222222"), "grey": (wolf("#888888"), 0.3)}`, models with the same bones, and how often one comes against 1 for
        the model itself. Each one that appears gets one of them and keeps it; `behavior.on(..., variant="black")` and `/mcfa variant` change it. sizes: the smallest and the largest, such
        as `(0.85, 1.15)` times the model, for one size `1.5`. behavior.breed lets them have young. flinch: how many degrees a blow throws it back for a moment, on top of whatever it does, 0 to 45; by itself a small creature a lot,
        a large one a little, and none that has a "hurt" clip. sways: what swings after its real movement, on top of every clip: bones or chains such as `[tail, left_ear, right_ear]`; by itself every
        `rig.chain` that points back or down, and `()` is none. weight: how heavy it moves: how long it takes to get going and to halt, how far it leans into a bend and gives way when it lands. 1 is what fits
        its size, 2 twice as heavy, 0 none of that. replaces: "ender_dragon" lets it come instead of the dragon of the End, in new worlds and in those where the dragon still lives. The bar with its health and name, the music, the portal,
        the egg, the gateways, the experience and calling it back with four crystals stay as they are; `xp` comes on top. It brings its own behavior: with behavior.feed("end_crystal") crystals heal it, and by themselves they do nothing for it. For any other creature, `wild` lets
        yours appear. Players get an item that puts it in the world with `/mcfa give <mod id>:<name>`.
        """
        from .fx.attached import Around, Attached, Lively
        from .fx.effect import Effect
        where = f"entity {name!r}"
        self._name(where, name, {**self.entities, **self.items})
        baked = model.bake()
        self._used(where, model, clips=True)
        for other in variants.values() if isinstance(variants, dict) else ():
            self._used(where, other[0] if isinstance(other, (tuple, list)) and other else other)
        self._cues(where, name, baked)
        moves = self._moves(where, baked, moves)
        if default_clip is None:
            default_clip = moves.get("idle") or next((c.name for c in baked.clips.values() if c.loop == "loop"), None)
        if on_death is False:
            on_death = Effect(length=0.05)
        if on_death is not None and not isinstance(on_death, str):
            on_death = self._inner_effect(f"{name}_death", on_death)
        attached, fogs, lively = [], [], []
        for i, a in enumerate(effects):
            if isinstance(a, Effect):                  # one without a place comes out of its middle
                a = Attached(next((b.name for b in baked.bones if b.cubes), baked.bones[0].name), a)
            if isinstance(a, Around):
                fogs.append(a)
            elif isinstance(a, Attached):
                attached.append((i, a))
            elif isinstance(a, Lively):
                lively.append(a)
            else:
                raise McfaError(where, f"effects: {a!r} is not something it can carry", "use fx.light(...), fx.loop(...), fx.lively(...) or fx.fog_around(...)")
        behavior = [self._behavior(name, i, b) for i, b in enumerate(behavior)]
        types = {getattr(b, "type", None) for b in behavior}
        if alive is False and types & WILL:
            raise McfaError(where, f"{', '.join(sorted(types & WILL))} is for something with a will of its own, and this is a thing", "leave out alive=False, or that behavior")
        if alive is None:
            lives = voice or {"hurt", "death"} & set(baked.clips) or any(c.speed for c in baked.clips.values()) or types & LIVES
            alive = bool(lives) and "mcforall:body" not in types
        health = 20.0 if health is None and alive else health
        if any(getattr(b, "type", None) == "mcforall:swim" and b.params["liquid"] != "water" for b in behavior):
            takes = {"fire": 0, **(takes or {})}       # it lives in lava
        sees = [b.params["within"] for b in behavior if getattr(b, "type", None) == "mcforall:hunt" and b.params["within"]]
        attributes = {**({"follow_range": max(sees)} if sees else {}), **(attributes or {})}
        seats = [getattr(s, "name", s) for s in ([seats] if isinstance(seats, str) or hasattr(seats, "pivot") else seats)]
        _shining(baked, [a.at for _, a in attached if a.level or any(map(_halo, getattr(a.effect, "emitters", ())))])
        _points(baked, seats, [*(a.at for _, a in attached), *(n for b in behavior for n in getattr(b, "locators", ())), *(x[3] for c in baked.clips.values() for x in c.effects)])
        attached = [a if a.effect is None or isinstance(a.effect, str) else replace(a, effect=self._inner_effect(f"{name}_{a.at}_{i}", _around(baked, a))) for i, a in attached]
        attached = [replace(a, rises=_undecided(baked, a.at)) for a in attached]
        self.entities[name] = Entity(name, baked, float(width), float(height), None if health is None else float(health), float(speed), default_clip,
                                     seats, moves, _look(where, baked, look), list(behavior),
                                     _parts(where, baked, hitboxes), on_death,
                                     "hurt" if "hurt" in baked.clips else None, "death" if "death" in baked.clips else None, attached, fogs,
                                     title=_title(where, name, title), voice=self._voice(where, name, voice), drops=_drops(where, drops), xp=int(xp),
                                     wild=_wild(where, wild), attributes=_attributes(where, attributes), takes=_takes(where, takes or {}), alive=alive, variants=_variants(where, baked, variants), sizes=_sizes(where, sizes), flinch=flinch,
                                     sways=_sways(where, baked, sways, look), weight=float(weight) if isinstance(weight, (int, float)) and 0 <= weight <= 5 else _heavier(where, weight))
        _enliven(where, self.entities[name], lively)
        self.entities[name].replaces = _replaces(where, replaces, alive, behavior, self.entities)
        if flinch and not alive:
            raise McfaError(where, "flinch is for a creature, and this is a thing", "add alive=True, or leave flinch out")
        if flinch and (not isinstance(flinch, (int, float)) or not 0 < flinch <= 45 or self.entities[name].turns_freely()):
            raise McfaError(where, f"flinch={flinch!r} is not possible", "use 0 to 45 degrees; what physics turn, or leans when it swims, has none")
        return self.entities[name]

    def scenery(self, name: str, model, width: float = 1.0, height: float = 1.0, solid=False, default_clip: "str | None" = None, effects=(),
                behavior=(), title=None, wild=None, variants=None, sizes=(1, 1)) -> Entity:
        """Add something that only stands there: a furnace, a lamp, a statue, a floating rune. It has clips, flags, lights,
        effects and fog like an entity, but nobody can hit it, push it, aim at it or set it on fire; it has no health and does
        not move. Put it in the world with `/mcfa place <mod id>:<name>`, and take it away with `/mcfa remove`.

        width, height: of the picture, in blocks. solid: False to walk through it, True to fill the blocks of width x height
        with invisible barriers, or (wide, high, deep) in blocks; wide is from left to right as you look at its front.
        default_clip, effects, title: as in mod.entity. behavior: only `behavior.on(...)`, with the events used, near, away, spawn, every,
        day, night and when: `on("used", toggle="lit")` makes a lamp that players switch, and `on("when", when="world.gate==1", flag="open")` a gate that goes with a number. wild: `behavior.scatter(...)` lets it stand in the world by itself.
        `/mcfa give` gives an item that places it. variants, sizes: as in mod.entity, so that not every rock is the same; what is solid has one size.
        """
        where = f"scenery {name!r}"
        if solid is True:
            solid = (max(1, round(width)), max(1, round(height)), max(1, round(width)))
        if solid and (len(solid) != 3 or not all(isinstance(v, int) and 1 <= v <= 8 for v in solid)):
            raise McfaError(where, f"solid={solid!r} is not possible", "use True, False or (wide, high, deep) in whole blocks, 1 to 8 each")
        for b in behavior:
            if getattr(b, "type", None) != "mcforall:on" or b.params["event"] not in ("used", "near", "away", "spawn", "every", "day", "night", "when"):
                what = f"on({b.params['event']!r})" if getattr(b, "type", None) == "mcforall:on" else getattr(b, "type", b)
                raise McfaError(where, f"{what} is not for scenery, which has no will and no health",
                                "use behavior.on with used, near, away, spawn, every, day, night or when, or make it with mod.entity")
        if wild is not None and not getattr(wild, "chunks", 0):
            raise McfaError(where, f"wild={wild!r} is not for scenery", 'use behavior.scatter(["plains", "#is_forest"], chunks=12)')
        e = self.entity(name, model, width, height, alive=False, speed=0, default_clip=default_clip, effects=effects, behavior=behavior, title=title, variants=variants, sizes=sizes)
        if solid and e.sizes != (1.0, 1.0):
            raise McfaError(where, "it is solid, and blocks have one size", "leave out sizes=, or solid=")
        e.wild = wild
        e.scenery, e.solid, e.hurt_clip, e.death_clip = True, tuple(solid) if solid else None, None, None
        return e

    def item(self, name: str, picture, title=None, tool: bool = False, lore=(), glint: bool = False, stack: int = 64, lasts: int = 0, damage: "float | None" = None,
             swings: "float | None" = None, food=None, recipe=None, does=(), wear=None, held: "float | None" = None, press=None, drink: bool = False,
             leaves: "str | None" = None, arrow: bool = False, enchants: "str | None" = None, enchanted=None, disc: "str | None" = None):
        """Add an item to carry: a wand, a weapon, a horn, a bomb, a snack, a key, a hat, armor. `/mcfa give <mod id>:<name>` gives one, and it is in the creative menu of Java.

        picture: shapes of `art`, `item.draw(...)`, a Model, a bone of one (the staff that a creature holds, with what hangs on it), or the path of a square .png of 16, 32 or 64 pixels. tool: hold it by its lower left corner, as a sword; a model then has its
        handle at the bottom. title: its name, or one per language. lore: a line of text below the name, or a list of them, each also per language: `lore={"en_us": "Still warm", "nl_nl": "Nog warm"}`. glint: shine as if enchanted. stack: how many go
        together, 1 to 99. lasts: how often it can be used before it breaks. damage: of a blow, two for a heart (a hand has 1, an iron sword 6); swings:
        blows per second (a hand 4, a sword 1.6). food: `(points, saturation)`: bread is (5, 6); add True to eat it when not hungry too. recipe: `item.recipe(...)`, `item.cooked(...)`, `item.cut(...)` or `item.smithed(...)`, or a list of them.
        wear: `item.wear("chest", mat.metal("#8a93a0"), armor=6)` to put it on. press: `item.press("bow", full=1.2)` when its button is held down: a bow, a staff that charges, a shield. held: how long an item that is a model is in a hand, in pixels (16 for a block);
        default 22 for a tool and 9 for the rest, 0 for flat. It has its real shape there from 1.21.11 on, and before that when its boxes turn around one axis at most by 45 degrees.
        drink: it is drunk and not eaten; without food= also when somebody is not hungry, and `item.on("eaten", ...)` says what comes of it. leaves: the item that is left when one is used up, such as "glass_bottle".
        arrow: bows and crossbows of the game shoot it as an arrow, and `item.on("landed", ...)` says what happens where it hits. The game of Bedrock players draws a bow only for who has an ordinary arrow as well.
        enchants: an item of the game, "iron_sword": it takes the enchantments that this one takes, at the table and in an anvil. enchanted: what it has from the start: `{"sharpness": 3}`, also of `mod.enchantment`.
        disc: music that a jukebox plays with it, of `mod.music` (its first track) or a record of the game, "cat".
        does: a list of `item.on(...)`. Creatures drop it with `drops=[name]`, and it works by its name in behavior.tame, lure, ride and on("used", item=...).
        """
        from .behavior import _names
        from .item import _picture, _recipes
        from .model.ir import Item, Press, Wear
        where = f"item {name!r}"
        self._name(where, name, {**self.items, **self.entities})
        food = tuple(food) if food else (0, 0, True) if drink else None
        if food and (len(food) not in (2, 3) or not 0 <= food[0] <= 20 or not 0 <= food[1] <= 40):
            raise McfaError(where, f"food={food!r} is not possible", "use (points, saturation), such as (5, 6) for bread, and up to 20 points")
        if not 1 <= stack <= 99 or not 0 <= lasts <= 100000 or damage is not None and not 0 <= damage <= 1000 or swings is not None and not 0.1 <= swings <= 20:
            raise McfaError(where, f"stack={stack}, lasts={lasts}, damage={damage}, swings={swings} is not possible", "use a stack of 1 to 99, and 0.1 to 20 swings per second")
        recipe = _recipes(where, recipe)
        if wear is not None and not isinstance(wear, Wear):
            raise McfaError(where, f"wear={wear!r} is not possible", 'use item.wear("head", armor=2)')
        if held is not None and not (held == 0 or isinstance(held, (int, float)) and 2 <= held <= 64):
            raise McfaError(where, f"held={held!r} is not possible", "use 2 to 64 pixels, or 0 for flat")
        lore = _lore(where, lore)
        for b in (does := [does] if hasattr(does, "params") else list(does)):
            if getattr(b, "type", None) != "mcforall:item":
                raise McfaError(where, f"does: {getattr(b, 'type', b)!r} is not for an item", 'use item.on("used", ...)')
            if b.params["event"] == "eaten" and not food:
                raise McfaError(where, 'on("eaten") never happens: it is no food', "add food=(points, saturation)")
            if b.params["event"] in ("pressed", "charged", "released", "blocked") and not (press and (press.guard or b.params["event"] != "blocked")):
                raise McfaError(where, f"on({b.params['event']!r}) never happens: {'it holds no blow back' if press else 'its button cannot be held'}", 'add press=item.press("block", guard=1)' if b.params["event"] == "blocked" else 'add press=item.press("bow", full=1)')
            if b.params["event"] == "landed" and not arrow and not any(getattr(x, "params", {}).get("throw") for x in does):
                raise McfaError(where, 'on("landed") never happens: it throws nothing', 'add item.on("used", throw="itself", cost=1), or arrow=True')
            if b.params["event"] in ("worn", "struck") and not wear:
                raise McfaError(where, f"on({b.params['event']!r}) never happens: nobody can wear it", 'add wear=item.wear("head")')
        if press is not None:
            if not isinstance(press, Press):
                raise McfaError(where, f"press={press!r} is not possible", 'use item.press("bow", full=1)')
            if food or wear:
                raise McfaError(where, f"its button cannot do both: press and {'food' if food else 'wear'}", "leave one of them out")
            press = replace(press, looks=[_picture(where, p, tool, self.root)[0] for p in press.looks])
        if enchants is not None and (not isinstance(enchants, str) or enchants[:1] == "#" or enchants in self.items):
            raise McfaError(where, f"enchants={enchants!r} is not possible", 'use an item of the game, such as "iron_sword"')
        enchanted = {_names(where, n, own=True)[0]: level for n, level in dict(enchanted or {}).items()}
        if any(not isinstance(level, int) or not 1 <= level <= 255 for level in enchanted.values()):
            raise McfaError(where, f"enchanted={enchanted!r} is not possible", 'use a level from 1 to 255: {"sharpness": 3}')
        if disc is not None and not isinstance(disc, str):
            raise McfaError(where, f"disc={disc!r} is not possible", 'use the name of mod.music, or a record of the game: "cat"')
        if leaves is not None:
            leaves = _names(where, leaves, own=True)[0]
        art, model = _picture(where, picture, tool, self.root)
        self._used(where, getattr(picture, "model", picture))
        self.items[name] = Item(name, _title(where, name, title), art, bool(tool), lore, bool(glint), 1 if lasts or wear or disc and stack == 64 else int(stack), int(lasts),
                                damage, swings, (int(food[0]), float(food[1]), len(food) == 3 and bool(food[2])) if food else None, recipe,
                                [self._behavior(name, i, b, "item") for i, b in enumerate(does)], model, (22 if tool else 9) if held is None else float(held), wear, press, drink=bool(drink), leaves=leaves, arrow=bool(arrow), enchants=enchants, enchanted=enchanted, disc=disc)
        return name

    def enchantment(self, name: str, fits, title=None, levels: int = 1, changes=None, does=(), rarity: str = "common", found=("table", "loot", "trades"), curse: bool = False, without=()) -> str:
        """Add an enchantment: `mod.enchantment("frost", "weapon", levels=3, does=item.on("hit", inflict=("slowness", 4)))`. Players find it as those of the game, and `/enchant @s <mod id>:<name> 2` puts it on what they hold.
        It works for everybody, also for who has no mod. Bedrock players read its name among the lines below the item, and see the glint.

        fits: what it can be on: "sword", "axe", "weapon" (both, and more), "bow", "crossbow", "trident", "mace", "pickaxe", "tool", "fishing_rod", "helmet", "chestplate", "leggings", "boots", "armor", "anything" (that wears down),
        an item of the game or of this mod, a tag such as "#swords", or a list of those. title: its name, or one per language. levels: the highest, 1 to 10. changes: what is different of who holds or wears it, for each level, as
        in `mod.status`: `{"speed": 0.05}`. does: a list of `item.on(...)` with "hit", "struck", "held", "worn" or "landed" (what a bow with it shot, or a trident), for players; damage, heal and chance go with the level.
        rarity: "common", "uncommon", "rare" or "very_rare": how often it comes, and how much experience it asks. found: where: at the "table", in "loot" on random books and things, in "trades" of librarians, and on what
        "mobs" carry; () for nowhere. curse: red, and a grindstone leaves it. without: enchantments that cannot be on the same thing: `["fire_aspect"]`."""
        from .behavior import _names
        from .model.ir import Enchantment
        where = f"enchantment {name!r}"
        self._name(where, name, self.enchantments)
        fits = [n if n in FITS else _names(where, n, own=True)[0] for n in ([fits] if isinstance(fits, str) else list(fits))]
        if not fits:
            raise McfaError(where, "it fits on nothing", f"use one of {', '.join(FITS)}, an item or a tag")
        if not isinstance(levels, int) or not 1 <= levels <= 10:
            raise McfaError(where, f"levels={levels!r} is not possible", "use a number from 1 to 10")
        if rarity not in ("common", "uncommon", "rare", "very_rare"):
            raise McfaError(where, f"rarity={rarity!r} is not known", "use common, uncommon, rare or very_rare")
        found = (found,) if isinstance(found, str) else tuple(found)
        if wrong := [f for f in found if f not in ("table", "loot", "trades", "mobs")]:
            raise McfaError(where, f"found={wrong[0]!r} is not known", "use table, loot, trades or mobs, or () for nowhere")
        for b in (does := [does] if hasattr(does, "params") else list(does)):
            if getattr(b, "type", None) != "mcforall:item":
                raise McfaError(where, f"does: {getattr(b, 'type', b)!r} is not for an enchantment", 'use item.on("hit", ...)')
            if b.params["event"] not in ("hit", "struck", "held", "worn", "landed"):
                raise McfaError(where, f"on({b.params['event']!r}) is not for an enchantment", 'use item.on with "hit", "struck", "held", "worn" or "landed"')
        self.enchantments[name] = Enchantment(name, _title(where, name, title), fits, levels, _changes(where, changes), [self._behavior(name, f"enchantment_{i}", b, "enchantment") for i, b in enumerate(does)], rarity, found, bool(curse),
                                              [_names(where, n, own=True)[0] for n in ([without] if isinstance(without, str) else without)])
        return name

    def outside(self, *names: str) -> None:
        """Say that something outside this mod changes these flags and numbers: somebody with `/mcfa flag` or `/mcfa number`, a datapack, another mod. `mcfa check` then takes every value of them as possible:
        `mod.outside("storm", "player.phase")`. A command in the mod itself needs no telling. names: as in when=."""
        for n in names:
            if not isinstance(n, str) or not re.fullmatch(r"[a-z][a-z0-9_.]*", n):
                raise McfaError("mod.outside", f"{n!r} is not a name", 'use the names of flags and numbers as in when=: mod.outside("storm", "player.phase")')
        self.from_outside |= set(names)

    def status(self, name: str, picture, title=None, bad: bool = True, changes=None, does=(), milk: bool = True) -> str:
        """Add a status effect: a curse, frostbite, a blessing. `inflict=("frostbite", 8, 2)` gives it for 8 seconds at level 2, in item.on, block.on, rule.on, behavior.melee and everywhere else, to players and creatures;
        with 0 seconds it takes it away. `/mcfa inflict @s <mod id>:<name> 30` tries it. Java players with the mod see the picture, its time and its level beside those of the game; Bedrock players read it above their hotbar,
        with the picture in the line, and Java players without the mod without the picture.

        picture: as of an item, `item.draw(...)`, a Model or the path of a square .png. title: its name, or one per language. bad: a harm (in red), or not. changes: what is different of who has it, for each level:
        `{"speed": -0.2, "health": 4}`. As a part of what it was, 0.5 for half more and -0.5 for half: "speed", "jump", "damage" (of a blow), "swings", "size", "gravity" and "mining". In points or blocks more: "health", "armor",
        "steady" (1: nothing pushes them away), "falls" (blocks that they can fall unhurt) and "reach". does: a list of `status.on(...)`. milk: False: milk does not take it away, and only `inflict=(name, 0)` does.
        It goes away when who has it dies, and stays through leaving the server. A higher level takes the place of a lower one, and of the same level the longer time counts."""
        from .item import _picture
        from .model.ir import Status
        where = f"status {name!r}"
        self._name(where, name, self.statuses)
        changes = _changes(where, changes)
        for b in (does := [does] if hasattr(does, "params") else list(does)):
            if getattr(b, "type", None) != "mcforall:status":
                raise McfaError(where, f"does: {getattr(b, 'type', b)!r} is not for a status effect", 'use status.on("every", ...)')
        if len(self.statuses) >= 256:
            raise McfaError(where, "there are 256 already", "make fewer")
        self.statuses[name] = Status(name, _title(where, name, title), _picture(where, picture, False, self.root)[0], bool(bad), changes, [self._behavior(name, f"status_{i}", b, "status") for i, b in enumerate(does)], bool(milk))
        return name

    def menu(self, name: str, *parts, title=None, rows: "int | None" = None, color: "str | None" = None, art=None, keeps: bool = False) -> str:
        """Add a screen with places for items, buttons, pictures and bars. `mod.block("mill", ..., holds="mill")` opens it at a click, and `opens="mill"` in item.on, block.on, rule.on, behavior.on and behavior.choice does it
        there; `/mcfa menu <mod id>:<name>` opens it for you. `mcfa look` draws it as players of Java see it, and those of Bedrock.

        parts: `menu.slot(2, 1)`, `menu.button(4, 1, "diamond", "Buy", rule.on("clicked", drop="diamond"), costs=("emerald", 3))`, `menu.picture(8, 0, "clock", "{time world.left}")`, `menu.bar(4, 1, "work", look="arrow")`. Parts
        may share a place when they have a `when=`: the first one that holds is there. title: above it, or one per language. rows: 1 to 6; default as many as its parts need.
        color: of the screen on Java, "#4a3a2c"; default the gray of the game. art: a picture of your own behind it on Java, the path of a .png of 176 pixels wide and 17 + 18 * rows high, or up to 114 + 18 * rows with what the player carries. The first place
        begins 8 pixels from the left and 18 from the top. keeps: things in its places stay there, for each player their own, as in an ender chest; without it they are given back when it closes. In a block they are in the block.

        Bedrock players get an ordinary chest with the same things at the same places: the game gives a mod no way to change what is behind them. Players of Java without the mod see it that way too."""
        from .behavior import _names
        from .item import _picture
        from .menu import _panel
        from .model.ir import Menu, MenuPart
        where = f"menu {name!r}"
        self._name(where, name, self.menus)
        parts = [p for one in parts for p in (one if isinstance(one, (list, tuple)) else [one])]
        if not parts or not all(isinstance(p, MenuPart) for p in parts):
            raise McfaError(where, "it needs parts", "use menu.slot(...), menu.button(...), menu.picture(...) and menu.bar(...)")
        least = max(y for p in parts for _, y in p.cells) + 1
        rows = least if rows is None else rows
        if type(rows) is not int or not least <= rows <= 6:
            raise McfaError(where, f"rows={rows!r} is not possible", f"use {least} to 6: its lowest part is in row {least - 1}, and the first row is 0")
        taken = {}
        for p in parts:
            for c in p.cells:
                if (there := taken.get(c)) and (there.when is None or "slot" in (there.kind, p.kind)):
                    raise McfaError(where, f"two things at column {c[0]}, row {c[1]}: {there.kind} and {p.kind}", "move one of them, or give the first one a when=, so that the next is there when it does not hold; a place for items shares with nothing")
                taken[c] = p
        slots = sum(len(p.cells) for p in parts if p.kind == "slot")
        if keeps and not slots:
            raise McfaError(where, "it has no places to keep things in", "add menu.slot(...), or leave out keeps=")
        out = []
        for i, p in enumerate(parts):
            what = p.picture
            if p.kind in ("button", "picture"):
                if isinstance(what, str) and not what.endswith(".png"):
                    what = _names(where, what, own=True)[0]
                    if what[0] == "#":
                        raise McfaError(where, f"picture={what!r} is a tag", "use the name of one item")
                else:
                    what = _picture(where, what, False, self.root)[0]
            out.append(replace(p, picture=what, does=[self._behavior(f"{name}_{i}", k, b, "menu") for k, b in enumerate(p.does)]))
        if color is not None and art is not None:
            raise McfaError(where, "it has a color and a picture", "leave one of them out")
        behind = _panel(where, rows, color, out)
        if art is not None:
            behind = _art(where, self.root, art, rows)
        above = behind[4:15, 8:90]
        light = bool(art is not None or color) and above[..., :3].mean() < 110 and above[..., 3].mean() > 128
        self.menus[name] = Menu(name, _title(where, name, title), rows, out, behind, bool(light), bool(keeps))
        return name

    def block(self, name: str, look, title=None, hardness: "float | None" = 1.5, tool=None, like: str = "stone", drops=None, light=0, turns: bool = False, solid: "bool | None" = None, slide: float = 0,
              power: int = 0, ground=(), holds: "int | str" = 0, makes=(), fuel=None, grows=None, wild=None, does=(), recipe=None, lore=(), stack: int = 64, flips: "bool | None" = None, high: "bool | None" = None,
              mixed: "bool | None" = None):
        """Add a block: ore, a wall, a lamp, a flower, a crop, a crate, a machine. It is an item too, `/mcfa give <mod id>:<name>`, that players put down and mine as any other.

        look: a color or a material, `{"up": GRASS, "*": DIRT}` per side, `block.plant(item.draw(...))`, or a Model with its front to the north. The block that is put down goes from
        -8 to 8 in x and z and from 0 to 16 in y; a larger model takes the blocks around it too, up to 3 in each direction: a door, a bed, an altar. They come and go together, and parts may stick out 7 pixels.
        `block.joined(...)` goes with what is beside it, as a fence, a pipe or a table; `block.cornered(...)` goes around corners; `block.stairs`, `block.slab`, `block.fence` and `block.pipe` are ready. A list for a plant that grows, one per
        stage, and `[at rest, at work]` for a machine. title: its name, or one per language. hardness: 0 breaks at once, stone is 1.5, iron 5; None: nobody breaks it. tool: what breaks it faster: "pickaxe",
        "axe", "shovel" or "hoe"; `("pickaxe", "iron")`: and nothing falls out of it without one of "wood", "stone", "iron" or "diamond" at least. like: the block of the game that it sounds like. drops: a list
        of names and `behavior.drop(...)`; without it itself, and [] for nothing. light: 0 to 15, or a list with one for each look. turns: its front looks at who puts it down. solid: False lets everybody walk
        through (default: only for plants). slide: 0 to 1, 1 is ice. power: of redstone that it gives, 0 to 15. ground: what it has to stand on: `["#dirt", "farmland"]`; "#dirt" is earth with anything on it, such as grass, in every version.
        holds: 9 to 54 places for items, in a screen as that of a chest, or the name of a `mod.menu`, with the places of that screen. makes: a list of `block.makes(...)`. fuel: what a machine burns, with the seconds that one of it lasts: `{"coal": 80, "#logs": 15}`; without it a machine needs none. grows: `block.grows(minutes=20)`. wild: `block.vein(...)` or `block.patch(...)`: where new land has it.
        flips: against a ceiling it hangs upside down (default: only stairs and slabs). high: nobody jumps over it (default: only fences).
        mixed: it lies turned one way here and another way there, as stone and sand of the game, so that a field of them shows no pattern (default: only what is the same on its four sides and loose all over: mat.stone, soil, cobble, ore, leaves,
        and what is mixed of those). Bedrock players see all of them the same way around.
        does: a list of `block.on(...)`. recipe: `item.recipe(...)`, `item.cut(...)` or another, or a list of them. lore, stack: as of an item. Structures take it by its name. Players on Java need the mod to join a server with blocks of its own."""
        from .block import plant, shapes
        from .export.icon import still
        from .item import Picture, _drawn, _recipes
        from .model.builder import Model
        from .model.ir import Block, Drop, Grows, Item, Joins, Vein
        from .behavior import _names, drop
        where = f"block {name!r}"
        self._name(where, name, {**self.items, **self.entities})
        from .block import Cornered, Joined
        joins, bends = look if isinstance(look, Joined) else None, look if isinstance(look, Cornered) else None
        look = [m for _, m in joins.pieces] if joins else [bends.straight, bends.outer, bends.inner] if bends else look
        given, models = list(look) if isinstance(look, (list, tuple)) else [look], []
        for one in given:
            if isinstance(one := _drawn(one), Picture):
                one = plant(one)
            if not isinstance(one, Model):
                m = Model(name, shade=0, density=1)        # 16 by 16, as the blocks around it
                m.tile = 16
                m.bone("block").box((16, 16, 16), one, center=(0, 8, 0))
                one = m
            models.append(one)
        whole = len(given) == 1 and not (joins or bends or turns) and not isinstance(given[0], (Picture, Model))
        from .model.mat import _loose
        turned = whole and (_even(given[0]) and all(map(_loose, given[0].values())) if isinstance(given[0], dict) else callable(given[0]) and _loose(given[0])) if mixed is None else bool(mixed)
        if turned and not whole:
            raise McfaError(where, "mixed is for a whole block that looks the same wherever it stands", "leave it out for a Model, a plant, a machine, and with turns=True")
        from .model import pieces
        baked = [m.bake() for m in models]
        for m in models:
            self._used(where, m)
        flips = next((m.flips for m in models if hasattr(m, "flips")), False) or bool(bends and bends.flips) if flips is None else bool(flips)
        high = bool(joins and joins.high) if high is None else bool(high)
        corners = []
        if joins:
            if grows or makes or turns:
                raise McfaError(where, "a block that joins others has one look and no front", "leave out grows=, makes= and turns=")
            baked = pieces.one_texture(baked)
            joins = Joins([(n, m) for (n, _), m in zip(joins.pieces, baked)], [n for n in joins.to if n not in (name, f"{self.id}:{name}")], joins.solid)
            sides = {"north", "south"} if any(n == "side" for n, _ in joins.pieces) else set()
            baked = [pieces.beside(joins, sides)]
            flips = False
        elif bends:
            if grows or makes:
                raise McfaError(where, "a block with corners has one look", "leave out grows= and makes=")
            baked, corners, turns = baked[:1], baked[1:], True
        flat = [getattr(m, "plant", None) for m in models]
        makes, does = ([x] if hasattr(x, "params") else list(x) for x in (makes, does))
        for what, all_, type_, word in (("makes", makes, "mcforall:makes", 'block.makes("iron_ingot", "raw_iron")'), ("does", does, "mcforall:block", 'block.on("used", ...)')):
            for b in all_:
                if getattr(b, "type", None) != type_:
                    raise McfaError(where, f"{what}: {getattr(b, 'type', b)!r} is not possible there", f"use {word}")
        stages = 0 if grows is None else len(baked)
        if not baked or grows is not None and not (isinstance(grows, Grows) and 2 <= stages <= 16) or grows is None and len(baked) > (2 if makes else 1):
            raise McfaError(where, f"{len(baked)} looks do not fit", "give one look; 2 to 16 with grows=block.grows(), or two with makes=[...]: at rest and at work")
        if grows is not None and (makes or holds):
            raise McfaError(where, "a plant that grows cannot hold things", "make two blocks")
        if not all(m.cube_count for m in [*baked, *corners]):
            raise McfaError(where, "there is nothing to see", "give its bones a box")
        span = pieces.ranges([*baked, *corners])
        if any(b - a > 2 for a, b in span):
            raise McfaError(where, f"its model is {' x '.join(str(b - a + 1) for a, b in span)} blocks", "a block is at most 3 blocks in each direction. mod.scenery takes larger things")
        if any(a != b for a, b in span):
            if joins or corners or flips:
                raise McfaError(where, "a block that joins others, has corners or flips is one block large", "keep x and z from -8 to 8 and y from 0 to 16; parts may stick out 7 pixels")
            if span[0] != (0, 0) or span[2] != (0, 0):
                turns = True                               # the game turns structures, and then what is beside it has to go along
            if wild is not None and (turns or not getattr(wild, "patch", False)):
                raise McfaError(where, "a block that is larger than one cannot lie in new land by itself", "only a tall one without a front can, with block.patch(...). mod.structure puts others there")
            for m in baked:
                if not pieces.cell(m, (0, 0, 0), span).cube_count:
                    raise McfaError(where, "there is nothing in the block that is put down", "that one goes from -8 to 8 in x and z and from 0 to 16 in y")
        if any(pieces.crossing(pieces.cell(m, at, span)) for m in [*baked, *corners] for at in pieces.cells(span)):
            raise McfaError(where, "a turned box goes from one block far into another", "make it of shorter ones: a turned box can stick out 7 pixels")
        tool, level = tool if isinstance(tool, (tuple, list)) and len(tool) == 2 else (tool, None)
        if tool not in (None, "pickaxe", "axe", "shovel", "hoe") or level not in (None, "wood", "stone", "iron", "diamond"):
            raise McfaError(where, f"tool={tool!r}, level={level!r} is not known", 'use "pickaxe", "axe", "shovel" or "hoe", or with what it is made of: ("pickaxe", "iron")')
        lights = [light] * len(baked) if isinstance(light, int) else list(light)
        if len(lights) != len(baked) or not all(isinstance(n, int) and 0 <= n <= 15 for n in lights) or not isinstance(power, int) or not 0 <= power <= 15:
            raise McfaError(where, f"light={light!r}, power={power!r} is not possible", "use 0 to 15, and for light a number or one for each look")
        if hardness is not None and not 0 <= hardness <= 10000 or not 0 <= slide <= 1 or not 1 <= stack <= 99:
            raise McfaError(where, f"hardness={hardness!r}, slide={slide!r}, stack={stack!r} is not possible", "use a hardness from 0, a slide of 0 to 1 and a stack of 1 to 99")
        screen = None
        if isinstance(holds, str):
            if holds not in self.menus:
                raise McfaError(where, f"there is no screen {holds!r}", "make it before the block: mod.menu(" + repr(holds) + ", menu.slot(2, 1), ...)")
            screen, holds = holds, len(self.menus[holds].slots())
            if not holds:
                raise McfaError(where, f"the screen {screen!r} has no places for items", f'add menu.slot(...), or open it with block.on("used", opens={screen!r})')
        elif type(holds) is not int or holds not in (0, 9, 18, 27, 36, 45, 54):
            raise McfaError(where, f"holds={holds!r} is not possible", "use 9, 18, 27, 36, 45 or 54, or the name of a mod.menu")
        fuel = {_names(where, n, own=True)[0]: seconds for n, seconds in dict(fuel or {}).items()}
        if fuel and not makes or not all(isinstance(v, (int, float)) and 0.05 <= v <= 86400 for v in fuel.values()):
            raise McfaError(where, "fuel is for a machine" if fuel and not makes else f"fuel={fuel!r} is not possible", 'use makes=[...] with fuel={"coal": 80}: seconds that one of it lasts')
        if makes and not holds:
            raise McfaError(where, "a machine needs a place for its things", "use holds=9, 18, 27, 36, 45 or 54, or the name of a mod.menu")
        recipe = _recipes(where, recipe)
        if wild is not None and not isinstance(wild, Vein):
            raise McfaError(where, f"wild={wild!r} is not possible", "use block.vein(...) or block.patch(...)")
        if drops is not None:
            drops = [drop(d) if isinstance(d, str) else d for d in ([drops] if isinstance(drops, (str, Drop)) else drops)]
            if not all(isinstance(d, Drop) for d in drops):
                raise McfaError(where, f"drops={drops!r} is not possible", 'use names, or behavior.drop("gem", (1, 3))')
        made = [shapes(pieces.cell(m, (0, 0, 0), span)) for m in ([pieces.beside(joins)] if joins else baked)]
        title = _title(where, name, title)
        self.blocks[name] = Block(name, title, baked, [s for s, _ in made], [f for _, f in made], -1.0 if hardness is None else float(hardness), tool, level, _names(where, like)[0], drops, lights,
                                  bool(turns), not any(flat) if solid is None else bool(solid), float(slide), power, _names(where, ground, own=True), holds,
                                  [self._behavior(name, f"makes_{i}", b, "block") for i, b in enumerate(makes)], grows, wild, [self._behavior(name, i, b, "block") for i, b in enumerate(does)], corners, joins, flips, high, span, screen, fuel, mixed=turned)
        self.items[name] = Item(name, title, flat[-1].art if flat[-1] else still(baked[0], 64, block=True), lore=_lore(where, lore), stack=int(stack), recipe=recipe, block=True)
        return name

    def structure(self, name: str, plan, wild=None, ground: "str | None" = None, rooms=None, ends=None, deep: int = 6):
        """Add something made of blocks that stands in new land by itself: a ruin, a camp, a shrine, a castle, a dungeon of rooms, a village. `/place structure <mod id>:<name>` puts one where you are, and
        `/locate structure <mod id>:<name>` finds the nearest. Everybody sees it, with or without the mod.

        plan: a `structure.Plan()`, or a list of them to choose from, each alone or with how often it comes: `[hut, (ruined_hut, 3)]`. The game turns it to one of four sides. At most 112 blocks in each direction.
        wild: `behavior.scatter(["plains"], chunks=400)`: about one in so many chunks; with place="cave" somewhere between the heights, with place="water" on the bottom. ground: "smooth" brings the land
        to its feet, "bury" fills what is around it, "leave" changes nothing (default: smooth, and leave in a cave or water).

        rooms: what the game builds on at the doors of the plan, `plan.door((4, 1, 0), "north", leads="hall")`, a different one each time: `rooms={"hall": [(corridor, 3), stairs], "chamber": [crypt, library]}`. Rooms are plans with doors
        of their own, and what a door leads to is a name in here. ends: plans with one door for where no room fits any more, such as a wall or a heap of rubble. deep: how many rooms come one after another, 1 to 20. All of it
        stays within 116 blocks of the first plan. What happens inside goes with `rule.on("enter", structure=name)`, `mod.music(..., structure=name)` and who lives there."""
        from .model.ir import Structure, Wild
        from .structure import MOST, Plan
        where = f"structure {name!r}"
        self._name(where, name, self.structures)

        def read(what: str, given) -> list:
            out = [p if isinstance(p, (tuple, list)) else (p, 1) for p in (given if isinstance(given, list) else [given])]
            if not out or not all(len(p) == 2 and isinstance(p[0], Plan) and isinstance(p[1], (int, float)) and 0 < p[1] <= 100 for p in out):
                raise McfaError(where, f"{what}={given!r} is not possible", "use a structure.Plan(), or a list of them such as [hut, (ruin, 3)]")
            for p, _ in out:
                if not p.blocks or max(p.size()) > MOST:
                    raise McfaError(where, f"{what}: a plan has no blocks" if not p.blocks else f"{what}: a plan is {' x '.join(map(str, p.size()))} blocks", f"fill it, up to {MOST} blocks in each direction")
            return [(p, float(w)) for p, w in out]
        plans = read("plan", plan)
        if wild is not None and (not isinstance(wild, Wild) or not wild.chunks or (wild.least, wild.most) != (1, 1) or wild.old):
            raise McfaError(where, f"wild={wild!r} is not possible", 'use behavior.scatter(["plains", "#is_forest"], chunks=400), without group= and old=: it comes with new land, one at a time')
        kinds = {"smooth": "beard_thin", "bury": "bury", "leave": "none"}
        if ground is not None and ground not in kinds:
            raise McfaError(where, f"ground={ground!r} is not known", 'use "smooth", "bury" or "leave"')
        if not isinstance(rooms or {}, dict) or not all(isinstance(n, str) and re.fullmatch(r"[a-z][a-z0-9_]*", n) for n in rooms or {}):
            raise McfaError(where, f"rooms={rooms!r} is not possible", 'give plans by a name: rooms={"hall": [corridor, stairs]}')
        if type(deep) is not int or not 1 <= deep <= 20:
            raise McfaError(where, f"deep={deep!r} is not possible", "use 1 to 20")
        rooms = {n: read(f"rooms[{n!r}]", p) for n, p in (rooms or {}).items()}
        self.structures[name] = Structure(name, plans, wild, kinds[ground or ("leave" if wild and (wild.cave or wild.water) else "smooth")], rooms, read("ends", ends) if ends is not None else [], deep)
        self._sources(name)
        return name

    def _sources(self, name: str) -> None:
        """What goes on in a plan by itself comes out of something that nobody sees."""
        from .fx import loop
        from .model.builder import Model
        from .model.mat import color
        made = {}
        for _, plan in self.structures[name].every():
            for effect, at, on in plan.effects:
                key = effect if isinstance(effect, str) else id(effect), on
                if key not in made:
                    m, made[key] = Model("source"), f"{name}_effect{len(made) + 1}"
                    m.bone("source").locator("out", (0, 0, 0)).box((0.1, 0.1, 0.1), color("#808080"), center=(0, 0.05, 0))          # a model has to have something; nobody can see this
                    self.scenery(made[key], m, width=0.2, height=0.2, effects=[loop(effect, "out", on=on)])
                plan.entity(made[key], at)
            plan.effects = []

    def _inner_effect(self, name: str, effect) -> str:
        if id(effect) not in self._given:
            self._given[id(effect)] = self.effect(name, effect), effect
            self.inner.add(name)
        return self._given[id(effect)][0]

    def _inner_sound(self, where: str, name: str, sound) -> "str | None":
        """The name of a sound that was given as a name, as a sound, or as a list of sounds."""
        from .sound import Sound
        if sound is None or isinstance(sound, str):
            return sound
        variants = [sound] if isinstance(sound, Sound) else list(sound) if isinstance(sound, (list, tuple)) else [sound]
        if not variants or not all(isinstance(v, Sound) for v in variants):
            raise McfaError(where, f"{sound!r} is not a sound", 'use a name, a sound such as sound.roar(), or a list of those sounds')
        if id(sound) not in self._given:
            self._given[id(sound)] = self.sound(name, *variants), sound
            self.inner_sounds.add(name)
        return self._given[id(sound)][0]

    def _cues(self, where: str, name: str, model) -> None:
        """Sounds and effects that a clip was given as they are get a name."""
        for c in model.clips.values():
            c.sounds = [(at, self._inner_sound(f"{where}, clip {c.name!r}", f"{name}_{c.name}_sound_{i}", s), *how) for i, (at, s, *how) in enumerate(c.sounds)]
            c.effects = [(start, end, e if isinstance(e, str) else self._inner_effect(f"{name}_{c.name}_effect_{i}", e), at) for i, (start, end, e, at) in enumerate(c.effects)]

    def _voice(self, where, name, voice):
        from .model.ir import Voice
        if voice is None:
            return None
        if not isinstance(voice, Voice):
            raise McfaError(where, f"voice={voice!r} is not a voice", "use behavior.voice(ambient=..., hurt=..., death=...)")
        return replace(voice, **{k: self._inner_sound(where, f"{name}_{k}", getattr(voice, k)) for k in ("ambient", "hurt", "death", "step")})

    def _behavior(self, entity: str, i, b, what: str = "entity"):
        """Effects and sounds that a behavior was given get a name, and names of this mod get its id."""
        params = dict(getattr(b, "params", {}))
        for key in getattr(b, "effects", ()):
            if params.get(key) is not None and not isinstance(params[key], str):
                params[key] = self._inner_effect(f"{entity}_{key}_{i}", params[key])
        for key in getattr(b, "sounds", ()):
            params[key] = self._inner_sound(f"{what} {entity!r}", f"{entity}_{key}_{i}", params.get(key))
        for key in (*getattr(b, "effects", ()), *getattr(b, "entities", ())):
            if params.get(key) and ":" not in params[key]:
                params[key] = f"{self.id}:{params[key]}"
        if params.get("steps"):
            params["steps"] = [self._behavior(entity, f"{i}_{k}", s, what) for k, s in enumerate(params["steps"])]
        return replace(b, params=params) if params else b

    @staticmethod
    def _moves(where, model, moves):
        out = {n: n for n in MOVES if n in model.clips and model.clips[n].loop == "loop"} | dict(moves or {})
        for name, clip in out.items():
            if name not in MOVES:
                raise McfaError(where, f"there is no way of moving called {name!r}", f"use {', '.join(MOVES)}")
            if clip not in model.clips or model.clips[clip].loop != "loop":
                raise McfaError(where, f"{clip!r} for {name!r} is not a looping clip of the model", "make it with loop=True")
        return out


def _even(sides: dict) -> bool:
    """Whether the four sides of a block are the same, so that nobody sees which way it lies."""
    from .model.geometry import OF_BODY
    given = {OF_BODY.get(k, k): v for k, v in sides.items()}
    first, *others = (given.get(k, given.get("*")) for k in ("north", "south", "west", "east"))
    return all(v is first or not callable(v) and v == first for v in others)


def _variants(where, model, variants) -> list:
    """Other models on the same bones."""
    from .model.ir import Variant
    out = []
    for name, given in (variants or {}).items() if isinstance(variants or {}, dict) else [(repr(variants), None)]:
        other, weight = given if isinstance(given, (tuple, list)) and len(given) == 2 else (given, 1.0)
        if not hasattr(other, "bake") or not isinstance(weight, (int, float)) or not 0 <= weight <= 1000:
            raise McfaError(where, f"variants: {name} is not possible", 'use {"black": wolf("#222222")}, or with how often it comes: {"black": (wolf("#222222"), 0.3)}')
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or name == "own":
            raise McfaError(where, f"variants: {name!r} is not possible as a name", 'use small letters, digits and _, and not "own", which is the model itself')
        baked = other.bake()
        mine, its = ({b.name: (b.parent, tuple(map(float, b.pivot)), tuple(map(float, b.rotation)), b.visible_when) for b in m.bones} for m in (model, baked))
        if list(mine) != list(its) or mine != its:
            wrong = next((n for n in [*mine, *its] if mine.get(n) != its.get(n)), None)
            raise McfaError(where, f"variant {name!r} has another skeleton" + (f": bone {wrong!r}" if wrong else ", in another order"),
                            "make both with one function that only changes boxes and materials: the bones, their places and visible_when stay the same")
        out.append(Variant(name, baked, float(weight)))
    return out


def _replaces(where: str, replaces: "str | None", alive: bool, behavior: list, others: dict) -> "str | None":
    if replaces is None:
        return None
    if not isinstance(replaces, str) or replaces.removeprefix("minecraft:") != "ender_dragon":
        raise McfaError(where, f"replaces={replaces!r} is not possible", 'use "ender_dragon"; any other creature of the game stays, and wild=behavior.wild([...]) lets yours live beside it')
    if not alive:
        raise McfaError(where, "the ender dragon is a creature, and this is a thing", "give it a behavior such as fly() and hunt(), or alive=True")
    if any(getattr(b, "type", None) == "mcforall:boss" for b in behavior):
        raise McfaError(where, "it would have two bars: the fight of the End shows one already", "leave out behavior.boss()")
    if any(b.params.get("become") for b in behavior if getattr(b, "type", None) == "mcforall:on"):
        raise McfaError(where, "what comes instead of the ender dragon cannot become something else: the fight of the End would wait for the first one", 'use a flag for its phases: on("low", flag="angry")')
    if other := next((n for n, e in others.items() if e.replaces and e.name != where.split("'")[1]), None):
        raise McfaError(where, f"{other!r} comes instead of the ender dragon already", "leave replaces= out of one of them")
    return "ender_dragon"


def _sizes(where, sizes) -> "tuple[float, float]":
    both = (sizes, sizes) if isinstance(sizes, (int, float)) else tuple(sizes)
    if len(both) != 2 or not all(isinstance(v, (int, float)) for v in both) or not 0.1 <= both[0] <= both[1] <= 10:
        raise McfaError(where, f"sizes={sizes!r} is not possible", "use the smallest and the largest, from 0.1 to 10 times the model: (0.85, 1.15)")
    return float(both[0]), float(both[1])


LANGUAGE = r"[a-z]{2,3}_[a-z]{2,4}"
ATTRIBUTES = ("armor", "armor_toughness", "knockback_resistance", "explosion_knockback_resistance", "follow_range", "step_height", "gravity",
              "jump_strength", "burning_time", "movement_efficiency", "water_movement_efficiency", "oxygen_bonus", "safe_fall_distance",
              "fall_damage_multiplier")
# Behaviors that make it want something
WILL = {f"mcforall:{n}" for n in ("wander", "hunt", "flee", "lure", "tame", "boss", "breed", "home", "guard", "herd", "melee", "breath", "throw", "attack")}
LIVES = {*WILL, "mcforall:fly", "mcforall:swim"}
DAMAGE = ("fire", "projectile", "explosion", "fall", "drowning", "freezing", "lightning")


# What an enchantment can be on: the items of the game, where those have to be for it to work, and one of them
FITS = {"sword": ("#minecraft:swords", "mainhand", "iron_sword"), "axe": ("#minecraft:axes", "mainhand", "iron_axe"), "weapon": ("#minecraft:enchantable/weapon", "mainhand", "iron_sword"),
        "bow": ("#minecraft:enchantable/bow", "mainhand", "bow"), "crossbow": ("#minecraft:enchantable/crossbow", "mainhand", "crossbow"), "trident": ("#minecraft:enchantable/trident", "mainhand", "trident"),
        "mace": ("#minecraft:enchantable/mace", "mainhand", "mace"), "pickaxe": ("#minecraft:pickaxes", "mainhand", "iron_pickaxe"), "tool": ("#minecraft:enchantable/mining", "mainhand", "iron_pickaxe"),
        "fishing_rod": ("#minecraft:enchantable/fishing", "mainhand", "fishing_rod"), "helmet": ("#minecraft:enchantable/head_armor", "head", "iron_helmet"), "chestplate": ("#minecraft:enchantable/chest_armor", "chest", "iron_chestplate"),
        "leggings": ("#minecraft:enchantable/leg_armor", "legs", "iron_leggings"), "boots": ("#minecraft:enchantable/foot_armor", "feet", "iron_boots"), "armor": ("#minecraft:enchantable/armor", "armor", "iron_chestplate"),
        "anything": ("#minecraft:enchantable/durability", "any", "iron_sword")}


def _changes(where, changes) -> dict:
    """What a status effect or an enchantment makes different of somebody."""
    from .status import CHANGES
    changes = dict(changes or {})
    for key, value in changes.items():
        if key not in CHANGES:
            raise McfaError(where, f"changes={{{key!r}: ...}} is not known", f"use one of {', '.join(CHANGES)}")
        low, high = CHANGES[key][3:]
        if not isinstance(value, (int, float)) or not low <= value <= high:
            raise McfaError(where, f"changes={{{key!r}: {value!r}}} is not possible", f"use a number from {low} to {high}")
    return changes


def _title(where, name: str, title, what: str = "title") -> dict:
    """The name for players per language. English is always there: clients without a translation read it."""
    plain = name.replace("_", " ").capitalize()
    out = {"en_us": plain} | (dict(title) if isinstance(title, dict) else {"en_us": title} if title is not None else {})
    for language, text in out.items():
        if not re.fullmatch(LANGUAGE, str(language)) or not isinstance(text, str) or not text.strip() or "\n" in text:
            raise McfaError(where, f"{what}: {language!r}: {text!r} is not possible", 'use one line of text, or one per language such as {"en_us": "Fire fox", "nl_nl": "Vuurvos"}')
    return out


def _lore(where, lore) -> list:
    """Lines below a name: one, or some, each a text or one per language."""
    from .behavior import _words
    return [_words(where, "lore", line, 200) for line in ([lore] if isinstance(lore, (str, dict)) else lore)]


def _art(where, root, art, rows: int):
    """What somebody drew to be behind a screen."""
    from PIL import Image
    path = Path(root or ".") / str(art)
    if not path.is_file():
        raise McfaError(where, f"art {str(art)!r} does not exist", "give the path of a .png from the folder of the project")
    with Image.open(path) as image:
        out = np.asarray(image.convert("RGBA"))
    if out.shape[1] != 176 or not 17 + 18 * rows <= out.shape[0] <= 114 + 18 * rows:
        raise McfaError(where, f"its art is {out.shape[1]} x {out.shape[0]} pixels", f"make it 176 wide and {17 + 18 * rows} high, or up to {114 + 18 * rows} with what the player carries")
    return out


def _drops(where, drops) -> list:
    from .behavior import drop
    from .model.ir import Drop
    out = [drop(d) if isinstance(d, str) else d for d in ([drops] if isinstance(drops, (str, Drop)) else drops)]
    for d in out:
        if not isinstance(d, Drop):
            raise McfaError(where, f"drops: {d!r} is not something to drop", 'use names of items, or behavior.drop("bone", (0, 2))')
    return out


def _wild(where, wild):
    from .model.ir import Wild
    if wild is not None and (not isinstance(wild, Wild) or wild.chunks):
        raise McfaError(where, f"wild={wild!r} is not possible", 'use behavior.wild(["plains", "#is_forest"])')
    return wild


def _attributes(where, attributes: dict) -> dict:
    out = {}
    for name, value in attributes.items():
        short = name.removeprefix("minecraft:")
        if short not in ATTRIBUTES:
            raise McfaError(where, f"attributes: {name!r} is not possible", f"use {', '.join(ATTRIBUTES)}; health, speed, width and height have their own place")
        out[short] = float(value)
    return out


def _takes(where, takes: dict) -> dict:
    out = {}
    for name, value in takes.items():
        if name not in DAMAGE and ":" not in name or not 0 <= value <= 100:
            raise McfaError(where, f"takes: {name!r}: {value!r} is not possible", f'use {", ".join(DAMAGE)}, or an id such as "minecraft:cactus", with a number from 0 to 100')
        out[f"#minecraft:is_{name}" if name in DAMAGE else name] = float(value)
    return out


def _shining(model, names) -> None:
    """Where a light is asked and a bone is named, that bone gets a locator in the middle of what gives light there, or else in the middle of its boxes by their size: in a lamp on a chain, the lamp."""
    from .model.solid import Solids
    bones, there = {b.name: b for b in model.bones}, {n for b in model.bones for n in b.locators}
    for name in dict.fromkeys(names):
        if name in there or name not in bones or not bones[name].cubes:
            continue
        boxes = Solids([bones[name]])
        size = boxes.half.prod(1) + 1e-6
        bright = np.array([model.glows(c) for c in bones[name].cubes])
        size = size * bright if bright.any() else size
        bones[name].locators[name] = tuple(round(float(v), 4) for v in size @ boxes.center / size.sum())


def _halo(e) -> bool:
    """Is it the soft glow around a light that something carries?"""
    return e.attach and e.sprite == "glow" and e.facing == "camera"


def _around(model, attached):
    """A light with a glow around it: how much of that glow is before the box that it comes out of."""
    from .model.solid import Solids
    at = next((b.locators[attached.at] for b in model.bones if attached.at in b.locators), None)
    boxes = Solids(model.bones)
    if at is None or not len(boxes) or not any(map(_halo, attached.effect.emitters)):
        return attached.effect
    bright = np.array([model.glows(c) for b in model.bones for c in b.cubes])
    inside = boxes.depth([at])[0] > -1
    of = inside & bright if (inside & bright).any() else inside
    if not of.any():
        return attached.effect
    wide = float(np.sort(boxes.half[of].max(0))[1]) / 16                # half of it, in blocks
    effect = copy(attached.effect)
    effect.emitters = [replace(e, hollow=min(0.6, 2 * wide / max(v for _, v in e.size))) if _halo(e) else e for e in effect.emitters]
    return effect


def _points(model, seats, others) -> None:
    """Where a locator is asked and a bone is named, that bone gets one: a seat on top of its boxes, anything else in the middle of them."""
    from .model.solid import Solids
    bones, there = {b.name: b for b in model.bones}, {n for b in model.bones for n in b.locators}
    for name in dict.fromkeys([*seats, *others]):
        if name in there or name not in bones:
            continue
        corners = Solids([bones[name]]).corners().reshape(-1, 3)
        if not len(corners):
            place = bones[name].pivot
        else:
            x, y, z = (corners.min(0) + corners.max(0)) / 2
            place = (x, corners[:, 1].max() if name in seats else y, z)
        bones[name].locators[name] = tuple(round(float(v), 4) for v in place)


def _undecided(model, at: str) -> bool:
    """Whether nobody said which way a place looks: not with `looks=`, and none of the bones above it is turned."""
    bones = {b.name: b for b in model.bones}
    bone = next((b for b in model.bones if at in b.locators), None)
    if bone is None or at in bone.looks:
        return False
    while bone:
        if any(abs(v) > 1e-6 for v in bone.rotation):
            return False
        bone = bones.get(bone.parent)
    return True


def _enliven(where, e, lively) -> None:
    """Give what lives by itself the bones that it moves with, on every way that the entity can look."""
    from .model.lively import enliven
    known = {b.name for b in e.model.bones}
    for o in lively:
        if o.at not in known:
            raise McfaError(where, f"fx.lively: there is no bone {o.at!r}", f"use one of: {', '.join(sorted(known))}")
        if o.at in [p.at for p in e.lively]:
            raise McfaError(where, f"fx.lively: {o.at!r} twice", "say all of it in one: fx.lively(ring, turn=30, bob=1)")
        if next(b for b in e.model.bones if b.name == o.at).foot:
            raise McfaError(where, f"fx.lively: {o.at!r} stands on the ground", "use a part that floats or turns, and no foot")
        for v in e.ways():
            enliven(v.model, o.at, bool(o.turn), bool(o.pulse[0] or o.stirs))
        if o.turn:                                     # what can be hit goes around with it
            e.parts = [replace(p, bone=f"{o.at}_turns") if p.bone == o.at else p for p in e.parts]
        e.lively.append(o)


def _look(where, model, look) -> Look | None:
    if look is None:
        return None
    if isinstance(look, Look):
        return look
    names = [getattr(b, "name", b) for b in ([look] if isinstance(look, str) or hasattr(look, "cubes") else look)]
    known = {b.name for b in model.bones}
    for n in names:
        if n not in known:
            raise McfaError(where, f"look: there is no bone {n!r}", "use bones of this model, from neck to head")
    # The head turns more than the bones before it
    share = [1.0] * (len(names) - 1) + [2.0]
    return Look([(n, round(w / sum(share), 4)) for n, w in zip(names, share)])


def _heavier(where, weight):
    raise McfaError(where, f"weight={weight!r} is not possible", "use 0 to 5: 1 is what fits its size, 0 starts, halts and turns without any")


def _sways(where, model, sways, look) -> list:
    """What swings after the body: (names, the way that they point). By itself every chain that points back or down and carries nothing but itself."""
    known = {b.name: b for b in model.bones}
    if sways is None:
        above = set()                                  # what something else hangs on, such as a spine with legs, or a neck with a head
        for b in model.bones:
            if b.foot or b.name in {n for n, _ in (look.bones if isinstance(look, Look) else _look(where, model, look).bones if look is not None else ())}:
                while b:
                    above.add(b.name)
                    b = known.get(b.parent)
        return [(list(names), way) for names, way in model.chains if not above & set(names) and all(n in known for n in names) and (way[2] > 0 or way[1] < -abs(way[2]) - abs(way[0]))]
    out = []
    for one in [sways] if isinstance(sways, str) or hasattr(sways, "cubes") or hasattr(sways, "points") else sways:
        names = [getattr(b, "name", b) for b in ([one] if isinstance(one, str) or hasattr(one, "cubes") else one)]
        for n in names:
            if n not in known:
                raise McfaError(where, f"sways: there is no bone {n!r}", "use bones of this model, such as a tail from rig.chain or an ear: sways=[tail, ear]")
        first, end = known[names[0]], known[names[-1]]
        tip = getattr(one, "points", None)
        if tip:
            tip = tip[-1]
        elif end.cubes:                                # to the far end of its last boxes
            tip = [2 * sum(c.origin[k] + c.size[k] / 2 for c in end.cubes) / len(end.cubes) - end.pivot[k] for k in range(3)]
        else:
            tip = end.pivot
        way = tuple(b - a for a, b in zip(first.pivot, tip))
        out.append((names, way if any(way) else (0.0, 0.0, 1.0)))
    return out


def _parts(where, model, hitboxes) -> list:
    """Each hitbox bone with the boxes below it that no other hitbox has, measured at rest."""
    from .model.ir import Part
    known = {b.name: b for b in model.bones}
    taken = {n for h in hitboxes for n in h.bones}
    children = {}
    for b in model.bones:
        children.setdefault(b.parent, []).append(b.name)
    out = []
    for h in hitboxes:
        for start in h.bones:
            if start not in known:
                raise McfaError(where, f"hitbox {h.name!r}: there is no bone {start!r}", "use bones of this model")
            corners, todo = [], [start]
            while todo:
                b = known[todo.pop()]
                for c in b.cubes:
                    corners += [[o - c.inflate for o in c.origin], [o + s + c.inflate for o, s in zip(c.origin, c.size)]]
                todo += [n for n in children.get(b.name, []) if n not in taken]
            if not corners and not h.size:
                raise McfaError(where, f"hitbox {h.name!r}: bone {start!r} has no boxes", "give size=(width, height)")
            xs, ys, zs = zip(*corners) if corners else ((0,), (0,), (0,))
            center = tuple(round((min(v) + max(v)) / 2, 2) for v in (xs, ys, zs)) if corners else known[start].pivot
            width, height = h.size or (max(max(xs) - min(xs), max(zs) - min(zs)) / 16, (max(ys) - min(ys)) / 16)
            out.append(Part(h.name, start, center, round(max(0.25, width) * 4) / 4, round(max(0.25, height) * 4) / 4, h.damage))
    return out


class _ActiveMod:
    """The mod that is being loaded. Only usable inside content files."""

    def __getattr__(self, name):
        if not _active:
            raise McfaError("mcforall.mod", "there is no project being loaded", "run your content through a command such as `mcfa build`")
        if name == "minecraft":
            _active[-1].chooses = True
        return getattr(_active[-1], name)


mod = _ActiveMod()


def active_detail() -> Detail:
    return _active[-1].detail if _active else Detail.STANDARD


def own_file(path) -> Path:
    """The path of a file as a project writes it: from the folder of the project, wherever the command was started."""
    path = Path(path)
    return _active[-1].root / path if _active and _active[-1].root and not path.is_absolute() else path


@contextmanager
def activate(m: Mod):
    _active.append(m)
    try:
        yield m
    finally:
        _active.pop()


def find_root(start: Path) -> Path:
    for d in (start, *start.parents):
        if (d / "mcfa.toml").is_file():
            return d
    raise McfaError(str(start), "this is not an MCForAll project (no mcfa.toml here or above)", "run `mcfa new <name>`, or use --project <dir>")


def parse_detail(value: str) -> Detail:
    try:
        return Detail[value.upper()]
    except KeyError:
        raise McfaError("detail level", f"unknown level {value!r}", "use lite, standard or epic") from None


def versions(root: Path) -> list[str]:
    """The versions of Minecraft that a project is for; the first one is the one to work with."""
    data = tomllib.loads((Path(root) / "mcfa.toml").read_text(encoding="utf-8")).get("project", {})
    wanted = data.get("minecraft") or [paths.PINNED["default"]]
    return [wanted] if isinstance(wanted, str) else list(wanted)


def load(root: Path, detail: str | None = None, minecraft: str | None = None) -> Mod:
    """Read mcfa.toml and run content/*.py in alphabetical order, every file once. They may import each other.

    minecraft: another version than the first one of mcfa.toml."""
    m, files = _opened(root, detail, minecraft)
    with _running(m.root), activate(m):
        for f in files:
            if getattr(sys.modules.get(f.stem), "__file__", None) == str(f):
                continue                           # an earlier file imported it, so it has run already
            module = _module(f)
            try:
                exec(compile(f.read_text(encoding="utf-8"), str(f), "exec"), module.__dict__)
            except McfaError as e:
                raise McfaError(f"{_place(e, f, m.root)}: {e.where}", e.cause, e.fix) from e
            except Exception as e:
                raise McfaError(_place(e, f, m.root), *advice(e)) from e
    return m


def mistakes(root: Path, detail: str | None = None, minecraft: str | None = None) -> "Mistakes | None":
    """Every mistake in the content of a project that `load` refuses, and what the checker says about what is whole."""
    from .check.checks import check
    from .collect import Collector
    m, files = _opened(root, detail, minecraft)
    collector = Collector(m, m.root, _place)
    with _running(m.root), activate(m), collector.imports():
        for f in files:
            if getattr(sys.modules.get(f.stem), "__file__", None) != str(f):
                collector.run(_module(f), f)
    if not collector.found:
        return None
    issues = check(m) if m.entities or m.items or m.effects or m.fogs or m.sounds else []
    return Mistakes(collector.found, [i for i in issues if collector.certain(i.where, i.cause)])


def _opened(root: Path, detail: str | None, minecraft: str | None) -> tuple[Mod, list[Path]]:
    """What mcfa.toml says, as a mod without content, and its content files."""
    root = Path(root).resolve()
    try:
        data = tomllib.loads((root / "mcfa.toml").read_text(encoding="utf-8"))["project"]
        for key, value in data.items():
            if key not in KEYS:
                close = near(key, KEYS, 1)
                raise McfaError("mcfa.toml", f"unknown key {key!r}", (f"did you mean {close[0]}? " if close else "") + f"[project] can hold: {', '.join(KEYS)}")
            if not isinstance(value, KEYS[key]):
                raise McfaError("mcfa.toml", f"{key} = {value!r} is not possible", f"write for example {_EXAMPLES.get(key, key + ' = ' + chr(34) + '...' + chr(34))}")
        m = Mod(data["id"], data.get("name", data["id"]), data.get("version", "0.1.0"),
                parse_detail(detail or data.get("detail", "standard")), root)
        m.minecraft = paths.use(minecraft or versions(root)[0])
        m.versions = [m.minecraft] if minecraft else versions(root)
        kept.use(m.cache("kept"))
        m.bundle = data.get("bundle", True)
        writers = data.get("authors", [])
        m.about = About(authors=tuple([writers] if isinstance(writers, str) else map(str, writers)),
                        **{k: data[k] for k in ("description", "license", "homepage", "source", "issues", "icon") if k in data})
    except tomllib.TOMLDecodeError as e:
        raise McfaError("mcfa.toml", str(e), "correct the file") from None
    except KeyError as e:
        raise McfaError("mcfa.toml", f"{e} is missing", 'it needs [project] with at least id = "my_mod"') from None
    files = sorted((root / "content").glob("*.py"))
    if not files:
        raise McfaError(str(root / "content"), "there are no content files", "add a .py file that calls mod.entity(...)")
    return m, files


@contextmanager
def _running(root: Path):
    """Content files may import each other while this lasts; afterwards they are forgotten for the next load."""
    content = str(root / "content")
    sys.path.insert(0, content)
    before, bytecode = set(sys.modules), sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        yield
    finally:
        sys.dont_write_bytecode = bytecode
        sys.path.remove(content)
        for name in set(sys.modules) - before:
            if str(getattr(sys.modules[name], "__file__", "") or "").startswith(content):
                del sys.modules[name]


def _module(file: Path) -> types.ModuleType:
    module = types.ModuleType(file.stem)
    module.__file__ = str(file)
    if file.stem not in sys.modules:                   # a file named like a library stays out of the way of that library
        sys.modules[file.stem] = module
    return module


_EXAMPLES = {"bundle": "bundle = false", "authors": 'authors = ["Somebody"]', "minecraft": 'minecraft = "26.2"'}


def _place(error: BaseException, file: Path, root: Path) -> str:
    line, tb = getattr(error, "lineno", None), error.__traceback__
    where = file
    while tb:
        name = tb.tb_frame.f_code.co_filename
        if name.startswith(str(root / "content")):
            where, line = Path(name), tb.tb_lineno
        tb = tb.tb_next
    return f"{where.relative_to(root)}:{line or 1}"
