"""Writing files so that the same content always gives the same bytes."""
import io
import json
import zipfile
from functools import lru_cache

import numpy as np
from PIL import Image

from ..kept import kept


def json_bytes(data, compact: bool = False) -> bytes:
    """compact: for large tables that nobody reads."""
    style = {"separators": (",", ":")} if compact else {"indent": 1}
    return (json.dumps(data, ensure_ascii=False, **style) + "\n").encode()


def covering(light: np.ndarray, *, opacity: bool) -> np.ndarray:
    """The same picture for who can only draw with ordinary transparency, such as a shader pack: light that would be added covers as much as it is bright.

    opacity: the picture is already multiplied by its opacity. Without it everything in it is light."""
    art = light.astype(float)
    cover = art.max(axis=2) if opacity else art[..., :3].max(axis=2)
    color = art[..., :3] * 255 / np.maximum(cover, 1)[..., None]
    return np.round(np.dstack([color, cover])).clip(0, 255).astype(np.uint8)


def png_bytes(texture: np.ndarray) -> bytes:
    return kept("png", (texture,), lambda: _png(texture.tobytes(), texture.shape))


@lru_cache(64)                       # Java and Bedrock get many of the same pictures, and small files take time to make
def _png(data: bytes, shape: tuple) -> bytes:
    out = io.BytesIO()
    Image.fromarray(np.frombuffer(data, np.uint8).reshape(shape), "RGBA" if shape[-1] == 4 else "RGB").save(out, "PNG", optimize=False, compress_level=9)
    return out.getvalue()


def zip_bytes(files: dict[str, bytes]) -> bytes:
    """A zip with sorted entries and a fixed date. Jars inside are small already."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type, info.external_attr = zipfile.ZIP_STORED if name.endswith(".jar") else zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, files[name])
    return out.getvalue()
