"""MCForAll: build complete Fabric mods for Java and Bedrock players from Python.

Content files use this module only:

    from mcforall import Model, mat, mod
"""
from importlib import import_module
from pathlib import Path

__version__ = (Path(__file__).parent / "VERSION").read_text().strip()

# Public names and where they live. Loaded on first use, so `import mcforall` stays cheap.
_PUBLIC = {
    "Model": "mcforall.model.builder",
    "Bone": "mcforall.model.builder",
    "ClipBuilder": "mcforall.anim.clip",
    "Detail": "mcforall.model.ir",
    "McfaError": "mcforall.errors",
    "Mod": "mcforall.project",
    "mod": "mcforall.project",
    "mat": "mcforall.model.mat",
    "rig": "mcforall.model.rig",
    "shape": "mcforall.model.shape",
    "gait": "mcforall.anim.gait",
    "wings": "mcforall.anim.wings",
    "arms": "mcforall.anim.arms",
    "chains": "mcforall.anim.chains",
    "life": "mcforall.anim.life",
    "attack": "mcforall.anim.attack",
    "motion": "mcforall.anim.motion",
    "physics": "mcforall.anim.physics",
    "fx": "mcforall.fx",
    "behavior": "mcforall.behavior",
    "item": "mcforall.item",
    "art": "mcforall.item.art",
    "block": "mcforall.block",
    "structure": "mcforall.structure",
    "rule": "mcforall.rule",
    "status": "mcforall.status",
    "menu": "mcforall.menu",
    "sound": "mcforall.sound",
    "Patch": "mcforall.model.paint",
}
__all__ = list(_PUBLIC)


def __getattr__(name):
    if name not in _PUBLIC:
        raise AttributeError(f"module 'mcforall' has no attribute {name!r}")
    if _PUBLIC[name].endswith("." + name) and name.islower() and name != "mod":
        return import_module(_PUBLIC[name])
    return getattr(import_module(_PUBLIC[name]), name)
