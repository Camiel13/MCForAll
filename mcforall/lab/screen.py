"""Reads the picture of the hidden display (Xvfb writes it to a file in XWD format)."""
import struct
from pathlib import Path

import numpy as np


def grab(framebuffer: Path) -> np.ndarray:
    """The screen as (height, width, 3) uint8."""
    data = framebuffer.read_bytes()
    head = struct.unpack(">25I", data[:100])
    header_size, width, height, order, bits, line, colors = head[0], head[4], head[5], head[7], head[11], head[12], head[19]
    if bits != 32:
        raise ValueError(f"unexpected display format ({bits} bits)")
    start = header_size + colors * 12
    pixels = np.frombuffer(data, np.uint8, line * height, start).reshape(height, line // 4, 4)[:, :width]
    return (pixels[..., 2::-1] if order == 0 else pixels[..., 1:]).copy()
