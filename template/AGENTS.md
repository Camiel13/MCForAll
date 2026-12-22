# {{name}}

A Minecraft mod made with MCForAll. Everything is in `content/*.py`; `mcfa.toml` holds the id, version and detail level.

1. Change a file in `content/`.
2. `mcfa check` finds mistakes.
3. `mcfa preview` draws the model and its clips in `.mcfa/preview/`. Open those images and improve what you see. Repeat until the shape is recognizable,
   nothing flickers, loops do not jump, feet do not slide, and attacks wind up, hit and recover.
4. `mcfa review` shows every part up close and names what looks bare, stiff or loose. Repair the ugliest thing, and look again.
5. `mcfa build` writes the mod to `dist/`: one file for players and one for servers, with every other mod they need inside.
6. `mcfa lab start` opens a test world; `mcfa lab compare <entity>` puts preview and game next to each other,
   and `mcfa lab test` tries everything in the mod. Before you share it: `mcfa lab start --shipped` runs the finished files on their own.

For a mod that has Java of its own and only wants some things from here: `mcfa link <folder of that mod>` instead of `mcfa build`. It writes `mcfa/` there, with the
names of everything as a Java class and a page about how to call it.

`mcfa docs` shows pages about a subject, with examples that work: start with `mcfa docs modeling` for a model that looks good. `mcfa list` shows the API and `mcfa describe <name>` explains one
part: `shape`, `mat`, `rig` and `life` do most of the work for a model. Keep `bedrock-pack.lock.json` in git: without it
Bedrock players keep an old pack.
