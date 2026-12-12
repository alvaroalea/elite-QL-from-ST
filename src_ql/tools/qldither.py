"""Dithering engine for the QL Mode 8 palette (the GIMP layers of tools/qlassets.py).

Copied from the QL graphics kit: QL_SCUMM/scripts/lab_rooms.py (rgb_to_lab, diffuse_lab,
threshold_matrix, ordered_lab, parse_methods, dither). Local changes: the palette comes
from qlassets.QL_RGB and convert() scales to an exact target size.

Steps: GaussianBlur(sigma) with premultiplied alpha, LANCZOS resize, CIELAB (D65), then
the QL colour nearest in CIELAB with the chosen method:
  NONE              nearest colour, no dithering
  ORD[=N|=WxH][:A]  ordered, NxN or WxH threshold matrix (default 4x4), A = amplitude %
  ATK[=N]           Atkinson, N = % of the error propagated (100 = classic)
  FLOYD[=N]         Floyd-Steinberg, N = % of the error propagated (100 = classic)
Alpha is binary (>= alpha_threshold is opaque); transparent pixels neither receive nor
propagate error.
"""
import numpy as np
from PIL import Image, ImageFilter

# Same list as the kit's qlgfx.py (TRAMADOS_DEF): one GIMP layer each.
METHODS = "NONE,ORD=4,ORD=8,ATK=8,ATK=50,ATK,FLOYD=50,FLOYD"

# error diffusion kernels: (dx, dy, weight); with strength 1 they are the classic ones
KERNELS = {
    "ATK": tuple((dx, dy, 1 / 8) for dx, dy in ((1, 0), (2, 0), (-1, 1), (0, 1), (1, 1), (0, 2))),
    "FLOYD": ((1, 0, 7 / 16), (-1, 1, 3 / 16), (0, 1, 5 / 16), (1, 1, 1 / 16)),
}
WHITE = np.array([0.95047, 1.0, 1.08883])
M = np.array([[0.4124564, 0.3575761, 0.1804375],
              [0.2126729, 0.7151522, 0.0721750],
              [0.0193339, 0.1191920, 0.9503041]])


def rgb_to_lab(rgb):
    """rgb: (..., 3) in 0..255 -> CIELAB (D65)."""
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    t = (lin @ M.T) / WHITE
    f = np.where(t > (6 / 29) ** 3, np.cbrt(t), t / (3 * (6 / 29) ** 2) + 4 / 29)
    return np.stack([116 * f[..., 1] - 16,
                     500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], axis=-1)


def nearest(pal, L, a, b):
    best, bd = 0, 1e30
    for i, (pl, pa, pb) in enumerate(pal):
        d = (pl - L) ** 2 + (pa - a) ** 2 + (pb - b) ** 2
        if d < bd:
            best, bd = i, d
    return best


def diffuse_lab(lab, alive, pal_lab, kernel, strength):
    """Error diffusion dithering in Lab; returns palette indices. Pixels that are not alive
    (transparent) neither propagate nor receive error. strength multiplies the error."""
    h, w, _ = lab.shape
    work = lab.tolist()
    live = alive.tolist()
    pal = [tuple(p) for p in pal_lab.tolist()]
    kern = [(dx, dy, wt * strength) for dx, dy, wt in kernel]
    out = np.zeros((h, w), dtype=np.uint8)
    for y in range(h):
        row, arow = work[y], live[y]
        for x in range(w):
            if not arow[x]:
                continue
            L, a, b = row[x]
            best = nearest(pal, L, a, b)
            out[y, x] = best
            pl, pa, pb = pal[best]
            eL, ea, eb = L - pl, a - pa, b - pb
            for dx, dy, wt in kern:
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and ny < h and live[ny][nx]:
                    t = work[ny][nx]
                    t[0] += eL * wt
                    t[1] += ea * wt
                    t[2] += eb * wt
    return out


_MATRICES = {}


def threshold_matrix(w, h):
    """h x w threshold matrix with ranks 0..w*h-1. Bayer when it is square with side 2, 4 or 8;
    otherwise dispersed dots: each new cell is the one farthest (toroidal distance) from the
    cells already chosen; ties in reading order."""
    key = (w, h)
    if key in _MATRICES:
        return _MATRICES[key]
    if w == h and w in (2, 4, 8):
        m = [[0]]
        while len(m) < w:
            n = len(m)
            m = [[4 * m[y % n][x % n] + (0, 2, 3, 1)[(y // n) * 2 + (x // n)]
                  for x in range(2 * n)] for y in range(2 * n)]
        mat = np.array(m)
    else:
        cells = [(x, y) for y in range(h) for x in range(w)]
        chosen = [cells[0]]
        mat = np.zeros((h, w), dtype=np.int64)
        for rank in range(1, w * h):
            best, bd = None, -1
            for c in cells:
                if c in chosen:
                    continue
                d = min(min(abs(c[0] - q[0]), w - abs(c[0] - q[0])) ** 2 +
                        min(abs(c[1] - q[1]), h - abs(c[1] - q[1])) ** 2 for q in chosen)
                if d > bd:
                    best, bd = c, d
            chosen.append(best)
            mat[best[1], best[0]] = rank
    _MATRICES[key] = mat
    return mat


def ordered_lab(rgb, alive, pal_lab, params):
    """Ordered dithering: the offset is added in RGB. params = (width, height, amplitude)."""
    mw, mh, amp = params
    h, w, _ = rgb.shape
    mat = threshold_matrix(mw, mh)
    bias = (mat + 0.5) / (mw * mh) - 0.5
    bias = np.tile(bias, (h // mh + 1, w // mw + 1))[:h, :w]
    shifted = np.clip(rgb.astype(np.float64) + (bias * amp * 255.0)[..., None], 0, 255)
    lab = rgb_to_lab(shifted)
    pal = pal_lab[None, None, :, :]
    idx = np.argmin(((lab[:, :, None, :] - pal) ** 2).sum(axis=3), axis=2).astype(np.uint8)
    idx[~alive] = 0
    return idx


def parse_methods(text):
    """'ORD=3,ATK=50,FLOYD' -> [(label, name, value)]; ORD: (width, height, amplitude)."""
    aliases = {"ORD": "ORD", "ORDERED": "ORD", "ATK": "ATK", "ATKINSON": "ATK",
               "FLOYD": "FLOYD", "FS": "FLOYD", "FLOYD-STEINBERG": "FLOYD", "NONE": "NONE"}
    result = []
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        name, _, val = item.partition("=")
        key = aliases.get(name.strip().upper())
        if key is None:
            raise SystemExit("unknown dithering method: %s (use NONE, ORD, ATK, FLOYD)" % name)
        if key == "ORD":
            size, _, amp = val.partition(":")
            sw, _, sh = size.lower().partition("x")
            mw = int(sw) if sw else 4
            mh = int(sh) if sh else mw
            if mw < 1 or mh < 1:
                raise SystemExit("invalid ORD matrix: %s" % val)
            value = (mw, mh, float(amp) / 100.0 if amp else 1.0)
        else:
            value = float(val) / 100.0 if val else 1.0
        label = key + ("=%s" % val.strip() if val else "")
        result.append((label, key, value))
    if not result:
        raise SystemExit("empty method list")
    return result


def dither(rgb, alive, palette, method):
    _, key, value = method
    pal = np.asarray(palette, dtype=np.uint8)
    pal_lab = rgb_to_lab(pal)
    if key == "ORD":
        idx = ordered_lab(rgb, alive, pal_lab, value)
    elif key == "NONE":
        idx = diffuse_lab(rgb_to_lab(rgb), alive, pal_lab, (), 0.0)
    else:
        idx = diffuse_lab(rgb_to_lab(rgb), alive, pal_lab, KERNELS[key], value)
    out = np.zeros(idx.shape + (4,), dtype=np.uint8)
    out[..., :3] = pal[idx]
    out[..., 3] = np.where(alive, 255, 0)
    out[~alive, :3] = 0
    return out


def convert(im, size, palette, methods=METHODS, sigma=0.6, alpha_threshold=128):
    """RGB(A) image -> [(label, RGBA image of `size` in `palette` colours)], one per method."""
    im = im.convert("RGBa")
    if sigma > 0:
        im = im.filter(ImageFilter.GaussianBlur(sigma))
    arr = np.asarray(im.resize(size, Image.Resampling.LANCZOS).convert("RGBA"))
    rgb, alive = arr[..., :3], arr[..., 3] >= alpha_threshold
    return [(m[0], Image.fromarray(dither(rgb, alive, palette, m), "RGBA"))
            for m in parse_methods(methods)]
