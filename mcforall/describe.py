"""`mcfa list` and `mcfa describe`: the public API straight from its docstrings."""
import inspect
import re

import mcforall

from .errors import McfaError


def _add_entry(out: dict[str, object], name: str, thing: object) -> None:
    out[name] = thing
    if inspect.ismodule(thing) or inspect.isclass(thing):
        for part, value in vars(thing).items():
            package = hasattr(thing, "__path__")       # a package says in __all__ what is public
            is_local_class = inspect.isclass(value) and (value.__module__ == thing.__name__ or part in getattr(thing, "__all__", ()))
            if part.startswith("_") or not (inspect.isfunction(value) or isinstance(value, property) or (package and inspect.isclass(value)) or is_local_class):
                continue
            listed = part in getattr(thing, "__all__", ())
            if package and not listed:
                continue
            if inspect.isfunction(value) and (not value.__module__.startswith("mcforall")
                                              or inspect.ismodule(thing) and not package and not listed and value.__module__ != thing.__name__):
                continue
            if (value.fget if isinstance(value, property) else value).__doc__:
                out[f"{name}.{part}"] = value
                if is_local_class:                     # what rig.chain and others return has methods of its own
                    out |= {f"{name}.{part}.{k}": v for k, v in vars(value).items() if inspect.isfunction(v) and v.__doc__ and not k.startswith("_")}


def catalog() -> dict[str, object]:
    """Every public name, with the methods and functions below it."""
    from .lab import bench, trial

    out: dict[str, object] = {}
    for name in mcforall.__all__:
        if name == "mod":
            continue  # the same methods as Mod
        _add_entry(out, name, getattr(mcforall, name))
    for name, module in (("trial", trial), ("bench", bench)):
        _add_entry(out, name, module)
    return out


def summary(thing) -> str:
    """The first line of its docstring, in whole sentences."""
    text = (inspect.getdoc(thing) or "").split("\n\n")[0].split("\n")
    if len(text) == 1 or text[0][-1:] in ".:)":
        return text[0]
    ends = [m.end() for m in re.finditer(r"[.](?= |$)", " ".join(text))]
    return " ".join(text)[:max([e for e in ends if e <= len(text[0])], default=min(ends, default=len(text[0])))]


def describe(name: str) -> str:
    items = catalog()
    if name.startswith("mod."):
        name = "Mod." + name[4:]
    found = [k for k in items if k == name] or [k for k in items if k.lower().split(".")[-1] == name.lower()]
    if not found:
        raise McfaError(f"describe {name!r}", "there is no such name", "see `mcfa list`")
    out = []
    for key in found:
        thing = items[key]
        try:
            signature = str(inspect.signature(thing)) if callable(thing) else ""
        except ValueError:
            signature = ""
        out.append(f"{key}{signature}\n\n{inspect.getdoc(thing)}")
        if "." not in key or inspect.isclass(thing):
            above = [key] + [key.rpartition(".")[0] + "." + c.__name__ for c in thing.__mro__[1:-1]] if inspect.isclass(thing) else [key]
            parts = [f"  {k} - {summary(v)}" for a in above for k, v in items.items() if k.startswith(a + ".")]
            out += ["\n".join(parts)] if parts else []
    return "\n\n".join(out)
