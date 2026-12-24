"""What has to happen in this mod, played in the real game by `mcfa lab test`. Every function is one test: see `mcfa docs lab own`."""


def a_blow_hurts_the_lantern(t):
    lantern = t.spawn("lantern")
    t.hit(lantern)
    t.expect("it loses health", lambda: lantern.health < 10)
