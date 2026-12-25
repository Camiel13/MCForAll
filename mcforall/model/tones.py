"""Few colors that belong together, as in the pictures of the game: a row of tones from one color, and a picture brought back to a small number of them."""
import numpy as np

STEPS = 6                          # outline, dark, shade, the color itself, light, highlight
DARKER = (0.48, 0.64, 0.82)        # how light the first three are beside the color itself
LIGHTER = (0.34, 0.68)             # how far the last two go towards white
COLD, WARM, RED = 4.6, 1.75, 0.6   # where the sky, the sun and red lie among the hues, in radians: shadows turn towards the sky and lights towards the sun
YELLOWS = (0.6, 2.05)              # but from yellow and orange a shadow turns towards red: gold gets orange, and not green


def ramp(color, contrast: float = 1.0) -> np.ndarray:
    """(STEPS, 3): one color from its outline to its highlight. A dark tone is also a little cooler and a light one warmer and paler, so it does not look like the same color with black mixed in."""
    light, a, b = space(np.asarray(color, float)[:3])
    light = min(max(light, 0.30), 0.90)                # what is nearly black or white keeps some room on both sides
    contrast *= 1 - 0.20 * min(1.0, max(0.0, (light - 0.78) / 0.12))         # a bone or a feather has soft shadows, not black ones
    full, hue, out = np.hypot(a, b), np.arctan2(b, a), []
    for k in range(STEPS):
        if k < 3:
            much = 1 - (1 - DARKER[k]) * contrast
            new, rich, goal, turn = light * max(0.12, much), full * max(0.2, much) ** 0.62, RED if YELLOWS[0] < hue < YELLOWS[1] else COLD, (0.75 * (hue - YELLOWS[0]) if YELLOWS[0] < hue < YELLOWS[1] else 0.30) * (1 - much)
        else:
            much = 0.0 if k == 3 else LIGHTER[k - 4] * min(1.4, contrast)
            new, rich, goal, turn = light + (0.99 - light) * min(1, much), full * (1 - 0.55 * much), WARM, 0.42 * much
        way = (goal - hue + np.pi) % (2 * np.pi) - np.pi
        way = np.sign(way) * min(abs(way), turn)
        out.append((new, rich * np.cos(hue + way), rich * np.sin(hue + way)))
    return seen(np.array(out))


def shifted(color, lighter: float, full: float = 1.0) -> np.ndarray:
    """The same color so much lighter or darker (all of it is 1), and with this share of its saturation: the belly and the back of an animal, which are no light or shadow."""
    light, a, b = space(np.asarray(color, float)[:3])
    return seen((min(0.95, max(0.12, light + lighter)), a * full, b * full + 0.012 * (lighter > 0)))


def seen(at) -> np.ndarray:
    """From the numbers of `space` back to colors of 0 to 255. What no screen can show gets paler and keeps its hue."""
    at = np.array(at, float)
    for _ in range(12):
        lms = (at @ np.array([[1.0, 1.0, 1.0], [0.3963377774, -0.1055613458, -0.0894841775], [0.2158037573, -0.0638541728, -1.2914855480]])) ** 3
        c = lms @ np.array([[4.0767416621, -1.2684380046, -0.0041960863], [-3.3077115913, 2.6097574011, -0.7034186147], [0.2309699292, -0.3413193965, 1.7076147010]])
        wrong = (c < -0.002).any(-1) | (c > 1.002).any(-1)
        if not wrong.any():
            break
        at[..., 1:] = np.where(wrong[..., None], at[..., 1:] * 0.9, at[..., 1:])
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055) * 255


def space(color) -> np.ndarray:
    """Colors as numbers in which equal steps look equally large (Oklab)."""
    c = np.clip(np.asarray(color, float), 0, 255) / 255
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    lms = np.cbrt(c @ np.array([[0.4122214708, 0.2119034982, 0.0883024619], [0.5363325363, 0.6806995451, 0.2817188376], [0.0514459929, 0.1073969566, 0.6299787005]]))
    return lms @ np.array([[0.2104542553, 1.9779984951, 0.0259040371], [0.7936177850, -2.4285922050, 0.7827717662], [-0.0040720468, 0.4505937099, -0.8086757660]])


def few(color: np.ndarray, most: int, there: "np.ndarray | None" = None) -> np.ndarray:
    """The same picture in at most so many colors, each the middle of what it stands for. color: (h, w, 3). there: which texels count."""
    there = np.ones(color.shape[:2], bool) if there is None else there
    pixels = color[there].astype(float)
    if not len(pixels) or len(np.unique(np.round(pixels), axis=0)) <= most:
        return color
    at = space(pixels)
    # From dark to light in equal parts, and then every color to where its texels are. No dice, so that it is the same each time
    order = np.argsort(at[:, 0], kind="stable")
    middles = np.array([at[part].mean(0) for part in np.array_split(order, most)])
    far = np.linalg.norm(at[:, None] - middles[None], axis=2).min(1)
    for k in range(most // 3):                         # a few colors for what stands out, such as gold in stone
        one = int(np.argmax(far))
        middles[(k * 3 + 1) % most] = at[one]
        far = np.minimum(far, np.linalg.norm(at - at[one], axis=1))
    for _ in range(12):
        near = np.linalg.norm(at[:, None] - middles[None], axis=2).argmin(1)
        middles = np.array([at[near == k].mean(0) if (near == k).any() else middles[k] for k in range(most)])
    out = color.astype(float).copy()
    made = np.zeros_like(pixels)
    for k in range(most):
        if (near == k).any():
            made[near == k] = pixels[near == k].mean(0)
    out[there] = made
    return out


def calm(tone: np.ndarray, there: np.ndarray, same: "np.ndarray | None" = None) -> np.ndarray:
    """Tones without loose texels: one that is unlike all of its neighbors takes the tone that is most among them. same: numbers of parts; only those of the same part count."""
    out, (h, w) = tone.copy(), tone.shape
    for y, x in zip(*np.nonzero(there)):
        near = [tone[b, a] for b, a in ((y - 1, x), (y, x - 1), (y, x + 1), (y + 1, x)) if 0 <= b < h and 0 <= a < w and there[b, a] and (same is None or same[b, a] == same[y, x])]
        if len(near) >= 2 and tone[y, x] not in near:
            out[y, x] = max(sorted(set(near)), key=near.count)
    return out
