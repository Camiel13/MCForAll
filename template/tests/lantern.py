"""What has to happen in this mod, played by `mcfa test`. Every function is one test, and asks in the quickest way that can answer: see `mcfa docs testing`."""


def it_ducks_before_it_hops(t):
    """In Python: where a bone is in a clip."""
    hop = t.model("lantern").clip("hop")
    t.expect("down first", hop.at(0.25).bone("body").moved[1] < 0)
    t.expect("and then up", hop.at(0.45).bone("body").moved[1] > 3)


def nothing_of_it_jumps(t):
    """A recording: everything that it does in some seconds, to ask about afterwards."""
    r = t.record("lantern", seconds=5, calm=True)
    t.expect("it moves without a jerk", not r.jerks())
    t.never("it sinks into the ground", lambda now: now.high < 0, during=r)


def a_blow_hurts_it(t):
    """Played: a player who does something."""
    lantern = t.spawn("lantern")
    t.hit(lantern)
    t.expect("it loses health", lambda: lantern.health < 10)
