Write a Minecraft mod in Python: one project, for Java and Bedrock players, on 14 versions from 1.21.1 to 26.4.1.

This is the first release that you can install without the source. It needs only Python 3.12 or newer:

```
python3 -m venv mcforall
source mcforall/bin/activate            # Windows: mcforall\Scripts\activate
pip install ./mcforall-0.4.0-py3-none-any.whl
mcfa new my_mod
```

## New in 0.4.0

- **Rules for a whole mod**: tasks, small games, scores, teams and advancements.
- **Items**: bows, staffs, shields, drinks, enchantments and status effects of your own.
- **Blocks**: large ones, stairs, slabs, fences and pipes, crops, and machines with a screen.
- **Screens**: shops, bags and machines, as a window for Java and Bedrock players.
- **Structures**: dungeons and villages that the game builds from rooms.
- **Music** written as notes, for a place, a fight or a jukebox.
- **Models from Blockbench**, with their animations.
- **Faster to make**: a change is in the running game in seconds, and `mcfa look` tells more mistakes, with how to solve them.

## Good to know

- On Bedrock the pack and what the server sends are tested, but only a part of the picture was looked at.
- A mod cannot have biomes or dimensions of its own.
- `SHA256SUMS` holds the checksum of the file, and `gh attestation verify` proves that it was built here from this source.
