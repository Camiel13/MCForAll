# {{name}}

A Minecraft mod made with MCForAll. Everything is in `content/*.py`; `mcfa.toml` holds the id, version and detail level.

1. Change a file in `content/`.
2. `mcfa look` tells of everything you changed: all mistakes at once, what looks bare, stiff or loose, what is easy to forget, and which pictures to open.
3. Open those pictures. Repair the mistakes and the ugliest thing, and look again. Three rounds are usual: until the shape is recognizable, nothing flickers, loops do not
   jump, feet do not slide, and attacks wind up, hit and recover. For a close-up: `mcfa preview <entity> --close <bone>`.
4. `mcfa test` plays the tests in `tests/*.py`, in seconds: write a short one for everything that has to happen here, and for every mistake you repair (`mcfa docs testing`). Ask it in Python where that is enough (`t.model`, `t.damage`), of a
   recording for a fight (`t.record`), and only else with a player. Do not write scripts of your own around the lab; for numbers about a fight there is `mcfa test --measure <entity>`.
5. `mcfa build` writes the mod to `dist/`: one file for players and one for servers, with every other mod they need inside.
6. `mcfa lab start` opens a test world, and `mcfa lab reload` shows later changes in it; `mcfa lab compare <entity>` puts preview and game next to each other,
   and `mcfa lab test` tries everything in the mod, much faster after `mcfa lab start --only server` (then `--eyes`, with a client, for the rest). For photos and films: `mcfa lab start --world hall`, `mcfa lab stand <name> --of <entity>`, `mcfa lab shot <file> --stand <name>`. Before you share it: `mcfa lab start --shipped` runs the finished files on their own.

For a mod that has Java of its own and only wants some things from here: `mcfa link <folder of that mod>` instead of `mcfa build`. It writes `mcfa/` there, with the
names of everything as a Java class and a page about how to call it.

`mcfa names <word>` finds items, blocks, creatures, sounds and biomes of the game. The last lines of `mcfa build` say what can never work: repair that too.

`mcfa docs` shows the pages and their parts, with examples that work: start with `mcfa docs modeling` for a model that looks good. `mcfa docs <word>` reads only the part about that word. `mcfa list` shows the names of the whole API,
`mcfa list <subject or word>` what they do, and `mcfa describe <name>` explains one: `shape`, `mat`, `rig` and `life` do most of the work for a model, and `art` for the picture of an item (`mcfa docs picture`). Keep `bedrock-pack.lock.json` in git: without it
Bedrock players keep an old pack.

Keep this folder tidy. `.mcfa/` is for everything that is not the mod: the tool keeps its own things there, and what you make along the way goes in `.mcfa/work/`: scripts to try something, films, pictures,
copies, notes. Nothing of it gets into git or into the finished files. Remove it when the work is done. A script that stays useful goes in `tools/`.
