import asyncio, math, os, sys
import aiohttp, numpy as np
from PIL import Image

LON0, LON1 = 96.0, 132.0
LAT_N, LAT_S = 51.4, 26.0
Z = 8
OUT_W, OUT_H = 5200, 3670
CACHE = "work/basemap/tiles"

def merc_y(lat):
    lat = max(min(lat, 85.05), -85.05)
    r = math.radians(lat)
    return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2

def lon2x(lon, z): return (lon + 180) / 360 * (2 ** z)
def lat2y(lat, z): return merc_y(lat) * (2 ** z)

n = 2 ** Z
x0, x1 = int(lon2x(LON0, Z)), int(lon2x(LON1, Z))
y0, y1 = int(lat2y(LAT_N, Z)), int(lat2y(LAT_S, Z))
print(f"tiles x {x0}-{x1} ({x1-x0+1}) y {y0}-{y1} ({y1-y0+1}) total {(x1-x0+1)*(y1-y0+1)}")

os.makedirs(CACHE, exist_ok=True)

async def fetch(sess, x, y, sem):
    path = f"{CACHE}/{Z}_{y}_{x}.jpg"
    if os.path.exists(path) and os.path.getsize(path) > 2000:
        return True
    url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{Z}/{y}/{x}"
    async with sem:
        for attempt in range(3):
            try:
                async with sess.get(url, timeout=25) as r:
                    if r.status == 200:
                        data = await r.read()
                        if len(data) > 2000:
                            open(path, "wb").write(data)
                            return True
            except Exception:
                pass
            await asyncio.sleep(1.5 * (attempt + 1))
    return False

async def main():
    sem = asyncio.Semaphore(8)
    conn = aiohttp.TCPConnector(limit=16)
    async with aiohttp.ClientSession(connector=conn, headers={"User-Agent": "Mozilla/5.0"}) as s:
        tasks = [fetch(s, x, y, sem) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
        res = await asyncio.gather(*tasks)
    print("ok", sum(res), "fail", len(res) - sum(res))
asyncio.run(main())
