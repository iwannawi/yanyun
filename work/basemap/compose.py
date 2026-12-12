import math, os
import numpy as np
from PIL import Image

LON0, LON1 = 96.0, 132.0
LAT_N, LAT_S = 51.4, 26.0
Z = 8
OUT_W, OUT_H = 5200, 3670
CACHE = "work/basemap/tiles"

def merc_y(lat):
    lat = max(min(lat, 85.05), -85.05); r = math.radians(lat)
    return (1 - math.log(math.tan(r) + 1/math.cos(r)) / math.pi) / 2
lon2x = lambda lon: (lon+180)/360*(2**Z)
lat2y = lambda lat: merc_y(lat)*(2**Z)

x0 = int(lon2x(LON0)); x1 = int(lon2x(LON1))
y0 = int(lat2y(LAT_N)); y1 = int(lat2y(LAT_S))
cols, rows = x1-x0+1, y1-y0+1
W, H = cols*256, rows*256
canvas = np.zeros((H, W, 3), dtype=np.uint8)

for j in range(rows):
    for i in range(cols):
        p = f"{CACHE}/{Z}_{y0+j}_{x0+i}.jpg"
        im = Image.open(p).convert("RGB")
        if im.size != (256, 256): im = im.resize((256,256), Image.LANCZOS)
        canvas[j*256:(j+1)*256, i*256:(i+1)*256] = np.asarray(im)

# bbox 在拼接图中的像素位置（Mercator）
xl = lon2x(LON0)*256 - x0*256
xr = lon2x(LON1)*256 - x0*256
yt = lat2y(LAT_N)*256 - y0*256
yb = lat2y(LAT_S)*256 - y0*256
print("merc crop", round(xl), round(xr), round(yt), round(yb))

# 纵向重投影：输出行 lat 线性 → Mercator 行号
lats = np.linspace(LAT_N, LAT_S, OUT_H)
src_y = np.array([lat2y(float(l))*256 - y0*256 for l in lats])
i0 = np.clip(np.floor(src_y).astype(int), 0, H-2)
frac = (src_y - i0)[:, None, None]
g = canvas.astype(np.float32)
strip = g[i0] * (1-frac) + g[i0+1] * frac   # H_out × W × 3

# 横向裁剪并缩放到目标宽度
lo = int(round(xl)); hi = int(round(xr))
strip = strip[:, lo:hi, :]
img = Image.fromarray(np.clip(strip, 0, 255).astype(np.uint8))
img = img.resize((OUT_W, OUT_H), Image.LANCZOS)
img.save("work/basemap/full.png")
print("saved", img.size)
