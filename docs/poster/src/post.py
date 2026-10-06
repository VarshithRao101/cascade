"""Bloom + filmic tonemap for the hero render.

Run: blender -b --factory-startup -P post.py -- IN.exr OUT.png [EXPOSURE]
"""
import bpy, sys
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, DST = argv[0], argv[1]
EXPO = float(argv[2]) if len(argv) > 2 else 1.0

img = bpy.data.images.load(SRC)
w, h = img.size
px = np.empty(w * h * 4, np.float32)
img.pixels.foreach_get(px)
rgb = px.reshape(h, w, 4)[:, :, :3].astype(np.float64) * EXPO


def gblur(a, sigma):
    pad = int(3 * sigma)
    ap = np.pad(a, ((pad, pad), (pad, pad), (0, 0)))
    H, W = ap.shape[:2]
    fy = np.fft.fftfreq(H)[:, None]
    fx = np.fft.rfftfreq(W)[None, :]
    k = np.exp(-2 * (np.pi * sigma) ** 2 * (fx ** 2 + fy ** 2))
    out = np.empty_like(ap)
    for c in range(3):
        out[:, :, c] = np.fft.irfft2(np.fft.rfft2(ap[:, :, c]) * k, s=(H, W))
    return out[pad:pad + a.shape[0], pad:pad + a.shape[1]]


s = w / 2400.0
lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
bright = rgb * (np.clip(lum - 0.6, 0, None) / np.maximum(lum, 1e-6))[:, :, None]
bloom = np.zeros_like(rgb)
for sigma, wt in ((3, 0.14), (12, 0.10), (40, 0.08), (120, 0.07), (300, 0.05)):
    bloom += wt * gblur(bright, sigma * s)
rgb = rgb + bloom


def aces(x):
    return np.clip((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0, 1)

out = aces(rgb)
# vignette
yy, xx = np.mgrid[0:h, 0:w]
r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h * 0.6) / (h * 0.62)) ** 2)
out *= np.clip(1.05 - 0.35 * r ** 2, 0, 1)[:, :, None]
out = np.where(out <= 0.0031308, 12.92 * out, 1.055 * np.power(out, 1 / 2.4) - 0.055)
out += np.random.default_rng(1).normal(0, 0.006, out.shape)   # grain / dither
out = np.clip(out, 0, 1)

o = bpy.data.images.new("o", w, h, alpha=False, float_buffer=True)
o.colorspace_settings.name = "Non-Color"
rgba = np.concatenate([out, np.ones((h, w, 1))], axis=2).astype(np.float32)
o.pixels.foreach_set(rgba.ravel())
o.filepath_raw = DST
o.file_format = "PNG"
o.save()
print("WROTE", DST)
