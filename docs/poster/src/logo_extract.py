"""Pull the black bee symbol off the yellow logo photo and recolour it gold.

Run: blender -b --factory-startup -P logo_extract.py -- IN.jpeg OUT.png
"""
import bpy, sys
import numpy as np

src, dst = sys.argv[sys.argv.index("--") + 1:][:2]
img = bpy.data.images.load(src)
img.colorspace_settings.name = "Non-Color"      # read raw sRGB values
w, h = img.size
px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px)
rgb = px.reshape(h, w, 4)[:, :, :3]
lum = rgb @ np.array([0.299, 0.587, 0.114])
# symbol is near-black; the yellow (and its emboss shadow) is far brighter
alpha = np.clip((0.40 - lum) / (0.40 - 0.26), 0, 1)

ys, xs = np.where(alpha > 0.5)
pad = 6
y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad, h)
x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad, w)
alpha = alpha[y0:y1, x0:x1]
hh, ww = alpha.shape
# vertical gold gradient (blender rows go bottom -> top)
t = np.linspace(0, 1, hh)[:, None]
top, bot = np.array([1.0, 0.85, 0.30]), np.array([0.90, 0.60, 0.05])
col = (bot[None, None, :] * (1 - t[..., None]) + top[None, None, :] * t[..., None]) * np.ones((hh, ww, 1))
out = np.concatenate([col, alpha[..., None]], axis=2).astype(np.float32)

o = bpy.data.images.new("logo", ww, hh, alpha=True, float_buffer=True)
o.colorspace_settings.name = "Non-Color"
o.alpha_mode = "STRAIGHT"
o.pixels.foreach_set(out.ravel())
o.filepath_raw = dst; o.file_format = "PNG"; o.save()
print("WROTE", dst, ww, hh)
