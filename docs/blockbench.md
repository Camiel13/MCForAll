# Models from Blockbench

`Model.from_file` reads a project of [Blockbench](https://www.blockbench.net) with its bones, boxes, texture, locators and clips. What comes out is a `Model` as any other: the same checks, behavior, physics, pictures and Bedrock pack.

```python
from mcforall import Model, behavior as b, fx, mod

FEET = [f"{side}_{place}_leg" for side in ("left", "right") for place in ("front", "middle", "back")]
beetle = Model.from_file("models/beetle.bbmodel", feet=FEET)

# A file knows nothing of the game: say when the bite lands, and what is heard and seen
beetle.find_clip("bite").mark("hit", 0.4).sound("entity.spider.hurt", 0.3, pitch=1.4)
beetle.find_clip("bite").effect(fx.burst(color="#ffcf7a"), "mouth", 0.38, 0.45)

# Its bones take more boxes, as those of a model in Python
beetle.find("body").box((3, 2, 3), "#8a5f38", center=(0, 11, 2))

mod.entity("beetle", beetle, width=1.0, height=0.8, health=16, speed=0.16, behavior=[b.wander(), b.hunt("hurt"), b.melee("bite", damage=4, reach=1.6)])
```

The beetle of this example is [here](files/models/beetle.bbmodel): put it in the folder `models` of your project. The path starts at the folder of the project.

- **Files**: a project (`.bbmodel`) has everything in it, so that is best. Geometry of Bedrock and of GeckoLib works too: `Model.from_file("models/fox.geo.json")` takes `fox.png` and `fox.animation.json` from the same folder, or give them with `texture=` and
  `animations=`. Something else that Blockbench can open: open it there, and save it as a project.
- **Names** of bones stay as they are, with `_` for what is no letter or digit. A clip keeps what stands behind the last dot, so `animation.beetle.walk` is `walk`. Clips called `idle`, `walk`, `fly`, `hurt` and `death` play by themselves, as in [models](models.md). `mcfa look` shows all names.
- **Walking**: give `feet=`, the bones that stand on the ground. A looping clip in which they walk then gets the speed at which they stand still, and `mcfa check` says when a foot slides. Another speed: `model.find_clip("walk").set(speed=1.4)`.
- **More looks**: `texture="models/red.png"`, or the name of another texture in the project, gives the same model with other colors, for `variants=` of `mod.entity`. `glow="models/glow.png"` is a picture as large as the texture, with only the pixels that give
  light. Faces with an emissive texture and boxes with light emission give light by themselves.
- **Helpers**: what is hidden in Blockbench, with its eye closed, stays out: a hitbox, a body to work around. `without=["shadow"]` leaves out more.
- **Light and shadow**: a texture from a file mostly has its own, so nothing is painted over it. `shade=1` does that, as for models in Python.
- **Curves** between keyframes (smooth, bezier, step) and formulas that depend on the time, such as `math.sin(query.anim_time * 180)`, come along.

What cannot come along is told by `mcfa check`:

- meshes and splines: Bedrock draws creatures with boxes. Make that part of cubes;
- half see-through pixels: they are drawn solid;
- a texture that moves: the model has its first picture;
- inverse kinematics: bake it first, with "Bake Inverse Kinematics" in Blockbench;
- sounds, particles and instructions in clips: they are only names there. Add them to the clip, as above;
- formulas that ask for something of another game, such as `query.target_x_rotation`: that counts as 0. The head looks around by itself.

Use only models that you may share. A model on a website mostly belongs to whoever made it.
