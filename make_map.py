"""Generate map.jpg: a fictional terrain map for the simulator (deterministic, seed below).
Reads LAT0/LAT1/LON0/LON1, PAD_LAT/PAD_LON and TOWNS from index.html so the image lines up with the page.
Run: python make_map.py
"""
import re, math, random, io, base64
import numpy as np
from PIL import Image, ImageDraw

SEED, IW = 7, 4000
src = open('index.html', encoding='utf-8').read()
num = lambda k: float(re.search(rf'\b{k}=(-?[\d.]+)', src).group(1))
LAT0, LAT1, LON0, LON1, PL, PO = (num(k) for k in ('LAT0', 'LAT1', 'LON0', 'LON1', 'PAD_LAT', 'PAD_LON'))
towns = [(float(x), float(y)) for x, y in re.findall(r"\{n:'[^']*',x:(\d+),y:(\d+)\}", re.search(r'const TOWNS=.*', src).group(0))]
assert towns, 'TOWNS not found in index.html'

lat_min, lat_max, lon_min, lon_max = LAT0 - PL, LAT1 + PL, LON0 - PO, LON1 + PO
IH = round(IW * (lat_max - lat_min) / ((lon_max - lon_min) * math.cos(math.radians((LAT0 + LAT1) / 2))))
# world px (1000x600 theatre) -> image px
def img(x, y):
    lon, lat = LON0 + x / 1000 * (LON1 - LON0), LAT1 - y / 600 * (LAT1 - LAT0)
    return (lon - lon_min) / (lon_max - lon_min) * IW, (lat_max - lat) / (lat_max - lat_min) * IH

rng = np.random.default_rng(SEED); random.seed(SEED)
def fbm(octaves=6, base=6):
    out, amp, tot = np.zeros((IH, IW), np.float32), 1.0, 0.0
    for o in range(octaves):
        n = base * 2 ** o
        g = rng.random((max(2, round(n * IH / IW)), n), dtype=np.float32)
        out += amp * np.asarray(Image.fromarray(g).resize((IW, IH), Image.BICUBIC)); tot += amp; amp *= .5
    out /= tot
    return (out - out.min()) / (out.max() - out.min())

u = np.linspace(0, 1, IW, dtype=np.float32)[None, :].repeat(IH, 0)
f1, f2, f3 = fbm(), fbm(5, 4), fbm(4, 8)
ridge = np.exp(-((u - .42 + .06 * (f2 - .5)) / .11) ** 2)          # N-S hill range near the middle
elev = .35 * f1 + .45 * ridge + .3 * np.clip((u - .55) / .4, 0, 1) * f2
shore = .085 + .05 * (f2 - .5) + .02 * (f3 - .5)
sea = u < shore
# mountains: massifs (u, v, radius u, radius v, height) with ridged noise, so they get sharp crests and spurs
v = np.linspace(0, 1, IH, dtype=np.float32)[:, None].repeat(IW, 1)
crest = (1 - np.abs(2 * fbm(6, 6) - 1)) ** 2
MASSIFS = [(.30, .25, .09, .13, .6), (.70, .20, .14, .17, 1.0), (.62, .76, .11, .12, .8), (.47, .52, .07, .09, .5),
           (.82, .55, .08, .16, .7), (.20, .70, .06, .08, .35), (.55, .08, .08, .07, .55)]
mass = sum(h * np.exp(-((u - cu) / su) ** 2 - ((v - cv) / sv) ** 2) for cu, cv, su, sv, h in MASSIFS)
elev = elev + mass * (.3 + .9 * crest)
# 3 box-blur passes ≈ gaussian of sigma ~r, in float (PIL's 8-bit blur leaves contour bands in the hillshade)
def blur(a, r):
    for _ in range(3):
        for ax in (0, 1):
            c = np.cumsum(np.pad(a, [(r + 1, r) if i == ax else (0, 0) for i in range(2)], mode='edge'), axis=ax, dtype=np.float32)
            n = a.shape[ax]
            a = (np.take(c, np.arange(2 * r + 1, n + 2 * r + 1), axis=ax) - np.take(c, np.arange(n), axis=ax)) / (2 * r + 1)
    return a
# canyons: meandering seeded random walks heading west toward the sea, width varying along the course,
# carved as a deep narrow trench inside a wider valley
lines = Image.new('L', (IW, IH)); ld = ImageDraw.Draw(lines)
for su0, sv0, steps in [(.76, .30, 75), (.68, .70, 65), (.86, .47, 60), (.38, .18, 30), (.58, .90, 35)]:
    x, y, b, ph = su0 * IW, sv0 * IH, math.pi + random.uniform(-.6, .6), random.uniform(0, 6)
    for k in range(steps):
        b += random.gauss(0, .12) + .04 * math.sin(math.pi - b)  # course wanders, slowly pulled back toward west
        a = b + .8 * math.sin(k * .35 + ph) + .3 * math.sin(k * .9 + 2 * ph)  # meanders on top of the course
        nx, ny = x + 35 * math.cos(a), y + 35 * math.sin(a)
        ld.line([(x, y), (nx, ny)], fill=255, width=int(12 + 9 * math.sin(k * .23 + ph) + 4 * min(k, 12) / 12))
        x, y = nx, ny
        if x < (shore.mean() + .03) * IW: break
m0 = np.asarray(lines, np.float32) / 255
narrow, wide = blur(m0, 9), blur(m0, 50)
elev = elev - .4 * narrow / narrow.max() - .25 * wide / wide.max() * np.clip((u - shore) / .05, 0, 1)
elev = (elev - elev.min()) / (elev.max() - elev.min())
canyon = narrow / narrow.max()
moist = np.clip(1.25 - 1.7 * u + .5 * (f3 - .5), 0, 1)

lerp = lambda a, b, t: a + (np.array(b, np.float32) - a) * t[..., None]
dry = lerp(np.array((206, 194, 168), np.float32), (172, 154, 128), elev)
wet = lerp(np.array((160, 170, 140), np.float32), (158, 152, 126), elev)
col = dry + (wet - dry) * moist[..., None]
gy, gx = np.gradient(elev * 900)
# bare rock on steep slopes and canyon walls, pale scree on high peaks, a little green on canyon floors
steep = np.clip(np.hypot(gx, gy) / 2.5, 0, 1) ** 1.5
col = lerp(col, (150, 112, 86), .75 * np.maximum(steep, .6 * canyon))
col = lerp(col, (196, 190, 182), np.clip((elev - .72) / .2, 0, 1) * .8)
col = lerp(col, (128, 140, 104), np.clip(canyon - .75, 0, 1) * 2)
# hillshade, light from north-west
col *= np.clip(1 + .25 * (-(gx * -.7 + gy * -.7)) / 3, .7, 1.2)[..., None]
# sea + shallow coast
depth = np.clip((shore - u) / .06, 0, 1)
col[sea] = lerp(np.array((118, 150, 170), np.float32), (88, 118, 140), depth)[sea]
coast = (~sea) & (u < shore + .006)
col[coast] = col[coast] * .7 + np.array((225, 215, 190)) * .3
im = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8))
d = ImageDraw.Draw(im, 'RGBA')

# roads: minimum spanning tree between towns + coastal highway, drawn with a little wobble
P = [img(*t) for t in towns]
inT, edges = {0}, []
while len(inT) < len(P):
    i, j = min(((i, j) for i in inT for j in range(len(P)) if j not in inT), key=lambda e: math.dist(P[e[0]], P[e[1]]))
    edges.append((P[i], P[j])); inT.add(j)
edges.append((img(40, -60), img(60, 660)))
for a, b in edges:
    n = max(2, int(math.dist(a, b) / 40)); pts = [a]
    for k in range(1, n):
        t = k / n; pts.append((a[0] + (b[0] - a[0]) * t + random.uniform(-9, 9), a[1] + (b[1] - a[1]) * t + random.uniform(-9, 9)))
    pts.append(b)
    d.line(pts, fill=(120, 110, 95, 150), width=6, joint='curve'); d.line(pts, fill=(246, 242, 232, 255), width=3, joint='curve')
im.save('map.jpg', quality=84, optimize=True)
print('map.jpg', IW, 'x', IH)

# terrain.js for the 3D view: WebGL can't read map.jpg from file:// (tainted), so ship data URIs inside a script
EW = 600; EH = round(EW * IH / IW)
e8 = np.asarray(Image.fromarray((np.where(sea, 0, elev) * 255).astype(np.uint8)).resize((EW, EH), Image.BILINEAR))
buf = io.BytesIO(); im.resize((2048, round(2048 * IH / IW)), Image.LANCZOS).save(buf, 'JPEG', quality=80)
with open('terrain.js', 'w') as fh:
    fh.write(f"const TERRAIN={{w:{EW},h:{EH},elev:'{base64.b64encode(e8.tobytes()).decode()}',"
             f"tex:'data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}'}};\n")
print('terrain.js', EW, 'x', EH)
