# Files for viewers

## Scene export

`mcfa preview` writes `.mcfa/scene/<entity>.json` with the texture next to it. `"format": 1` goes up when a field changes
its meaning.

```json
{
  "format": 1,
  "entity": {"name": "wolf", "width": 0.6, "height": 0.9, "default_clip": "idle", "seats": []},
  "model": {
    "name": "wolf", "detail": "standard",
    "texture": {"file": "wolf.png", "width": 64, "height": 64},
    "bones": [{"name": "body", "parent": null, "pivot": [0, 6, 0], "rotation": [0, 0, 0], "locators": {},
               "cubes": [{"origin": [-2, 4, -3], "size": [4, 4, 6], "inflate": 0, "rotation": null, "pivot": null,
                          "uv": {"north": [0, 0, 8, 8]}}]}]
  },
  "clips": {"idle": {"length": 2, "loop": "loop", "tracks": {"body": {"rotation": [[0, [0, 0, 0]], [2, [0, 0, 0]]]}}}}
}
```

Parents come before children. `uv` is x, y, width, height in texels. `loop` is `loop`, `once` or `hold`. Tracks are linear between keys.
Directions and rotation order: [models](models.md).

## Event log

Every command adds lines to `.mcfa/events.jsonl`:

```json
{"time": 1797792502.079, "step": "preview", "status": "ok", "images": ["..."]}
```

`status` is `start`, `ok`, `warn` or `error`. An error has `where`, `cause` and `fix`.
