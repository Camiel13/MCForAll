"""What a mind can ask and do: see `behavior.mind`. These classes are the list; a function that is given to `behavior.mind` uses them, and nothing here runs in Python."""


def _game(self, *a, **k):
    raise RuntimeError("this only exists in the game: give the function to behavior.mind(...)")


class Someone:
    """Somebody that a mind knows of: its enemy, or who is near. Places are three numbers, in blocks: `foe.place.y`, `foe.place + (0, 2, 0)`, `(foe.place - me.place).length`.
    A place also has `flat`, its length without the height, `level`, the same way without the height, and `unit`, the same way with a length of 1."""
    whole = True                                       # `mcfa describe` shows all of it at once
    place = property(_game, doc="Where its feet are.")
    eyes = property(_game, doc="Where its eyes are.")
    look = property(_game, doc="The way that it looks, with a length of 1.")
    way = property(_game, doc="How it moves, in blocks per second: `foe.place + foe.way` is where it is in a second.")
    speed = property(_game, doc="How fast it moves, in blocks per second.")
    distance = property(_game, doc="Blocks of room between the two of them, 0 when they touch.")
    health = property(_game, doc="From 1, unhurt, to 0.")
    width = property(_game, doc="Blocks.")
    height = property(_game, doc="Blocks.")
    kind = property(_game, doc='What it is, such as "player" or "cow"; with the mod in front when it is not of the game: "my_mod:wolf".')
    name = property(_game, doc="Its name.")
    player = property(_game, doc="Whether it is a player.")
    alive = property(_game, doc="Whether it still lives and is in this world.")
    ground = property(_game, doc="Whether it stands on something.")
    flying = property(_game, doc="Whether it flies: with wings, with an elytra, or as somebody who builds.")
    water = property(_game, doc="Whether it is in water.")
    lava = property(_game, doc="Whether it is in lava.")
    swimming = property(_game, doc="Whether it swims: in water or lava, and not with its feet on the ground.")
    depth = property(_game, doc="Blocks from its feet up to the surface of the water or lava that it is in; 0 when it is dry.")
    burning = property(_game, doc="Whether it is on fire.")
    safe = property(_game, doc="Whether nothing can hurt it, such as somebody who builds or only watches.")
    sneaking = property(_game, doc="Whether it sneaks.")
    sprinting = property(_game, doc="Whether it runs.")
    blocking = property(_game, doc="Whether it holds up a shield.")
    using = property(_game, doc="Whether it is using what it holds: it eats, or draws a bow.")
    item = property(_game, doc='What it holds, such as "bow"; None for an empty hand.')
    enemy = property(_game, doc="Whom it is after, or None. Of a player: whom it hit last.")
    hurt = property(_game, doc="Seconds since somebody hurt it; 1000 when that is long ago.")
    sees_me = property(_game, doc="Whether this creature is in its view: in front of it, with nothing in between.")
    aims_at_me = property(_game, doc="Whether it looks straight at this creature.")


class Me(Someone):
    """The creature itself, which a mind is given. It has all that `Someone` has, what it remembers, and what is here: things to know, and things to do.

    Of what moves it (go, away, circle, step, stop, usual) the last one that it is told holds, until it is told something else; the same goes for `look`."""
    # ---- what it knows ----
    enemy = property(_game, doc="Whom it fights, or None. `me.enemy = who` changes that. `behavior.hunt` chooses one by itself.")
    owner = property(_game, doc="Whose it is, when that player is near, or None.")
    home = property(_game, doc="Where it belongs: the place of behavior.home, or where it came into the world.")
    hurt_by = property(_game, doc="Who hurt it last, or None.")
    busy = property(_game, doc="Whether an attack or another clip of its own plays.")
    time = property(_game, doc="Seconds of the world, which only go up: `me.until = me.time + 5`.")
    day = property(_game, doc="Whether it is day.")
    rain = property(_game, doc="Whether it rains.")
    light = property(_game, doc="How light it is here, 0 to 15.")
    holds = property(_game, doc="Whom it has in its claws or its mouth, or None: see `hold=` of behavior.at.")
    stuck = property(_game, doc="Whether it wants to go somewhere and hardly gets further.")

    def near(self, kinds="any", within=16):
        """Who is near, the nearest first, 32 at most. kinds: "players", "own" (its own kind), "monsters", "animals", "any", or a creature, a tag or a list, as `("cow", "#minecraft:undead")`. within: blocks, 64 at most; "players" alone it finds at any distance."""
    def nearest(self, kinds="any", within=16):
        """The nearest of those, or None. kinds, within: as for near."""
    def far(self, to):
        """Blocks between them. to: somebody or a place."""
    def sees(self, what):
        """Whether nothing is between its eyes and that. what: somebody or a place."""
    def ready(self, attack):
        """Whether an attack may begin. attack: the name of its clip. It rested long enough, its `when=` holds and nothing else plays."""
    def can(self, attack):
        """The same as ready, and it would reach its enemy from here. attack: the name of its clip."""
    def flag(self, name):
        """Whether a flag is on. name: of the flag. `me.do(flag="angry")` turns one on."""
    def number(self, name):
        """A number that behavior.on, `me.do(add=...)` and commands change. name: of the number; one that begins with "player." is about its enemy."""
    def heard(self, word, seconds=1):
        """Who of this mod called something with `me.call`, or None. word: what was called. seconds: how long ago at most."""
    def ahead(self, blocks, aside=0, up=0):
        """A place in front of it. blocks: how far. aside: blocks to its right. up: blocks higher."""
    def around(self, who, blocks, angle=0):
        """A place near somebody. who: they, or a place. blocks: how far from them. angle: degrees, 0 in front of them, where they look, 180 behind them."""
    def ground(self, place):
        """Where it can stand, below a place or up to 3 blocks above it; the same place when there is nothing. place: where to look."""
    def free(self, place):
        """Whether its body fits somewhere. place: where its feet would be."""
    def block(self, place):
        """The name of a block, such as "stone" or "air". place: where it is."""
    def find(self, block, within=12):
        """The place of the nearest such block, or None. block: a name, a tag or a list. within: up to 16 blocks. It looks once a second."""
    def surface(self, place):
        """The top of the water or lava at a place; the same place when that is dry. place: where to look. `me.go(me.surface(me.place))` goes up for air."""
    def shore(self, within=16):
        """The nearest dry ground where it can stand, or None. within: up to 24 blocks. It looks once a second."""
    def pool(self, within=16):
        """The nearest place where all of it fits in what it swims in, or None. within: up to 24 blocks. It looks once a second."""
    def cover(self, who, within=12):
        """The nearest place that somebody cannot see, or None. who: from whom it hides. within: blocks."""
    def clear(self, to, start=None):
        """Whether it can go somewhere in one straight line without touching anything: with its wings while it flies, else with its body. to: somebody or a place. start: from where; without it from where it is."""
    def blows(self, seconds):
        """How many times somebody hurt it lately, 128 at most: `if me.blows(3) > 4: me.attack("shake_off")`. seconds: how long back."""
    def random(self, least=0, most=1):
        """Any number between two. least, most: those two."""
    def chance(self, share):
        """True now and then. share: how often, 0.3 is three times out of ten."""
    def pick(self, things):
        """Any one of a list, or None when that is empty. things: the list."""

    # ---- what moves it ----
    def go(self, to, speed=1, near=0, height=None):
        """Go somewhere, around what is in between: on foot, through water, or through the air when it flies. True once it is there. to: somebody, whom it then follows, or a place. speed: times its usual speed.
        near: far enough at so many blocks. height: when it flies, blocks above the ground there. With `me.look` at something else it walks sideways or backwards; what flies or swims goes where its nose points, unless it has drift=True, and only its head looks."""
    def away(self, who, speed=1.3):
        """Away from something. who: somebody or a place. speed: times its usual speed."""
    def circle(self, who, blocks, side=1, speed=0.8, height=None):
        """Around something, facing it on foot. who: somebody or a place, such as `foe.place - (0, 4, 0)` for a shark below them. blocks: how far from it. side: 1 or -1, which way around. speed: times its usual speed. height: when it flies, blocks above the ground."""
    def step(self, ahead, aside=0, speed=1):
        """Move without a goal, as seen from where it looks. ahead: from -1, backwards, to 1. aside: from -1, to its left, to 1. speed: times its usual speed. What flies or swims turns that way as it goes, unless it has drift=True."""
    def stop(self):
        """Stand still, or hang in the air."""
    def usual(self):
        """Let the rest of its behavior decide: with an enemy it fights by itself, without one it wanders, goes home or follows its herd."""
    def look(self, at):
        """Look at something, whatever way it goes. at: somebody or a place. Without this it looks at its enemy while it stands or attacks, and else where it goes."""
    def jump(self, to=None):
        """Jump. to: somebody or a place, up to 12 blocks away and 5 higher; without it straight up. Also out of the water or lava that it swims in, from near the surface."""
    def rise(self):
        """Take off, for something with behavior.fly."""
    def land(self):
        """Come down again; over water or lava that it swims in, into that."""
    def push(self, way):
        """Move at once: a dash, or a blow that throws it back. way: how fast and which way, in blocks per second, such as `(foe.place - me.place).unit * 12`."""
    def let_go(self, to=None, high=4):
        """Let go of whom it holds. True when it held somebody. to: somebody or a place where they come down, thrown in an arc; without it they fall from where they are. high: blocks that they go up on their way there. A throw
        does not hurt by itself, the fall may. After 15 seconds it lets go anyway."""
    def teleport(self, to, look=None):
        """Be somewhere at once, when its body fits. True when that worked. to: the place. look: somebody or a place that it looks at from the first moment; without it, it looks the way that it did."""

    # ---- what it does ----
    def attack(self, name):
        """Begin one of its attacks, at its enemy. name: of its clip; `me.pick(["bite", "claw"])` and a name that a function gets work too. True when it began: not while another plays, or before it rested."""
    def do(self, who=None, *, clip=None, stay=False, effect=None, sound=None, at=None, flag=None, toggle=None, drop=None, heal=0, summon=None, count=1, most=8, become=None, run=None, gone=False, add=None,
           set=None, variant=None, say=None, earn=None, opens=None, keep=True):
        """All that behavior.on can do, with the same names, as in behavior.on: `me.do(clip="howl", sound="howl", summon="pup", count=2)`. who: the player that `say`, `earn`, `opens` and numbers of a player are about."""
    def call(self, word, within=24):
        """Tell the others of this mod something, which they get with `me.heard`. word: what it calls. within: blocks."""
    def note(self, text):
        """Say what it is up to, for whoever makes it. text: a word or two. `mcfa lab behave` shows how long it did what. Players never see it."""
