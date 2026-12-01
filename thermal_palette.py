"""
thermal_palette.py -- invert a false-colour (rainbow) thermal palette back to a
monotonic pseudo-intensity (0 = coldest colour in palette, 255 = hottest).

WHY: phone FLIR clips are exported with a rainbow palette (navy -> blue -> cyan
-> green -> yellow -> orange -> red -> pink -> white). cv2.COLOR_BGR2GRAY on that
palette is NOT monotonic with temperature -- e.g. red (hotter) has luminance ~95
while orange (cooler) has ~166 -- so warming/cooling at the nostrils can be
folded or inverted in a grayscale signal.

APPROXIMATION -- READ THIS:
  * The exact FLIR palette LUT is not available (the clips carry no colour bar).
    The control points below were ESTIMATED from pixel colour clusters measured
    in frames of the 24 FLIR_2026* clips (k-means over the hue path). They are an
    approximation of FLIR's rainbow-style palette, not FLIR's official table.
  * The output is a palette POSITION, not a temperature. FLIR apps usually
    auto-range the palette per frame (span follows scene min/max), so the same
    colour can mean different temperatures over time. Band-pass filtering removes
    slow drift from this, but abrupt re-ranging will still appear in the signal.
  * Pixels far from the palette curve (MSX edge-overlay lines, logo, compression
    artefacts) are returned as NaN and should be ignored by callers.
"""

import numpy as np

# Ordered cold -> hot, in BGR (OpenCV order). Estimated from the data; see above.
_CONTROL_BGR = np.array([
    [70, 5, 8], [87, 8, 5], [111, 29, 3], [160, 60, 2], [204, 89, 2],      # navy -> blue
    [211, 128, 3], [165, 143, 8], [133, 149, 17], [108, 156, 30],           # azure -> teal
    [70, 166, 58], [36, 179, 93], [14, 192, 133],                           # green
    [3, 208, 186], [7, 206, 236], [24, 151, 250],                           # yellow -> orange
    [36, 103, 249], [46, 61, 248], [65, 25, 245],                           # orange -> red
    [91, 49, 248], [109, 90, 248], [129, 126, 250], [147, 159, 250],        # red -> pink
    [169, 191, 250], [193, 217, 252], [230, 240, 254],                      # pink -> white
], dtype=np.float32)

LUT_SIZE = 256
MAX_DIST = 60.0      # BGR euclidean distance beyond which a pixel is "not palette"
_Q = 4               # quantisation step for the lookup cube (256/4 = 64 levels)


def _build_lut():
    seg = np.linalg.norm(np.diff(_CONTROL_BGR, axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)] / seg.sum()          # arc-length parameter 0..1
    u = np.linspace(0, 1, LUT_SIZE)
    return np.stack([np.interp(u, s, _CONTROL_BGR[:, c]) for c in range(3)], 1).astype(np.float32)


LUT_BGR = _build_lut()
_cube = None   # (64,64,64) float32: pseudo-intensity (or NaN) per quantised BGR


def _get_cube():
    global _cube
    if _cube is None:
        n = 256 // _Q
        g = (np.arange(n, dtype=np.float32) * _Q + _Q / 2)
        B, G, R = np.meshgrid(g, g, g, indexing="ij")
        pts = np.stack([B.ravel(), G.ravel(), R.ravel()], 1)
        out = np.empty(len(pts), np.float32)
        for i in range(0, len(pts), 16384):
            d = np.linalg.norm(pts[i:i + 16384, None, :] - LUT_BGR[None], axis=2)
            k = d.argmin(1)
            v = k.astype(np.float32) * (255.0 / (LUT_SIZE - 1))
            v[d[np.arange(len(k)), k] > MAX_DIST] = np.nan
            out[i:i + 16384] = v
        _cube = out.reshape(n, n, n)
    return _cube


def bgr_to_pseudo_intensity(frame_bgr):
    """Rainbow-palette BGR frame -> float32 pseudo-intensity (0..255, NaN = off-palette)."""
    q = (frame_bgr // _Q).astype(np.intp)
    return _get_cube()[q[..., 0], q[..., 1], q[..., 2]]


def is_rainbow_palette(frame_bgr, min_chroma=30.0, min_on_palette=0.8):
    """Heuristic: colourful frame whose pixels mostly lie on the palette curve.

    Grayscale / white-hot / synthetic footage has ~0 chroma and returns False,
    so callers keep the original grayscale path for it.
    """
    small = frame_bgr[::8, ::8]
    if small.ndim != 3:
        return False
    chroma = float(np.mean(small.max(2).astype(np.int16) - small.min(2)))
    if chroma < min_chroma:
        return False
    on = np.isfinite(bgr_to_pseudo_intensity(small)).mean()
    return bool(on >= min_on_palette)
