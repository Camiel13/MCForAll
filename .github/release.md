Write a Minecraft mod in Python: one project, for Java and Bedrock players, on 14 versions from 1.21.1 to 26.4.1.

It needs only Python 3.12 or newer:

```
python3 -m venv mcforall
source mcforall/bin/activate            # Windows: mcforall\Scripts\activate
pip install ./mcforall-0.5.0-py3-none-any.whl
mcfa new my_mod
```

## New in 0.5.0

- **Creatures with a mind of their own**: a Python function that decides what they do, and `b.fight`, which picks an attack and goes to where it works.
- **Movement with weight**: creatures get going, lean into a bend and halt by their size. Tails and ears swing after them, animals trot, run and hop at a natural pace, and what flies or swims goes where its nose points.
- **Smoother models**: bodies, limbs, horns and beaks with one skin, eyes, and coats that color a whole animal at once. Models can fade in and out.
- **Items drawn from shapes**, and blocks whose pattern goes on in the next one, both in the style of the game.
- **Livelier effects**: glowing parts that float, turn and pulse, smoke that rises out of the ground, and land that changes in a wave.
- **A world to begin in**: `mcfa lab world` makes one with your mod in it, to play in or to give away.
- **Checks that see more**, from legs that slide over the ground to rewards that nobody gets, and each says how to solve it.
- **On Bedrock** distant creatures keep moving, large wings stay in view, and players read how to get off what they ride.

## Good to know

- On Bedrock the pack and what the server sends are tested, but only a part of the picture was looked at.
- A mod cannot have biomes or dimensions of its own.
- `SHA256SUMS` holds the checksum of the file, and `gh attestation verify` proves that it was built here from this source.
