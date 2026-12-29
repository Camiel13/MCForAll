Write a Minecraft mod in Python: one project, for Java and Bedrock players, on 14 versions from 1.21.1 to 26.4.1.

It needs only Python 3.12 or newer:

```
python3 -m venv mcforall
source mcforall/bin/activate            # Windows: mcforall\Scripts\activate
pip install ./mcforall-0.6.0-py3-none-any.whl
mcfa new my_mod
```

## New in 0.6.0

- **Your own creature instead of the ender dragon**: the portal, the egg, the crystals and calling it back stay those of the game.
- **Bosses for a group**: `crowd` makes a creature stronger with every player that joins, and each of them has a pause of their own between two blows. `feed` lets it live on something nearby, such as a crystal.
- **More kinds of blows**: a wave that you jump over, a cone, one for each player, aiming again, and something that you can hit back.
- **Better flying**: gliding on still wings, legs that hang or lie back in the air, and heads and tails that reach for a place.
- **Large models**: horns, claws and ragged wings, a budget for giants, and something large stays visible when its feet are out of sight.
- **Attacks on command**: `/mcfa attack` and `/mcfa mind`, to try a fight or to film it.
- **Smaller Bedrock packs** for creatures with several lights, and checks that are faster and see more.

## Good to know

- On Bedrock the pack and what the server sends are tested, but only a part of the picture was looked at.
- A mod cannot have biomes or dimensions of its own.
- `SHA256SUMS` holds the checksum of the file, and `gh attestation verify` proves that it was built here from this source.
