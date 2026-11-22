"""羊ヶ丘展望台ボクセルジオラマ生成。 usage: python3 gen.py summer|winter"""
import numpy as np, sys, math
from scipy import ndimage as nd
VAR = sys.argv[1] if len(sys.argv) > 1 else 'summer'
WINTER = VAR == 'winter'
rng = np.random.default_rng(93)
NX = NY = 288; NZ = 104
PX, PY = 144, 144                      # 回転中心 = クラーク像
occ = np.zeros((NZ, NY, NX), bool)
rgb = np.zeros((NZ, NY, NX, 3), np.uint8)
kind = np.zeros((NZ, NY, NX), np.uint8)
K_TERR, K_GRASS, K_PATH, K_STATUE, K_PED, K_LEAF, K_TRUNK, K_SHEEP, K_LAV, K_BLD, K_ROOF, K_WOOD, K_CITY, K_DOME, K_FLOWER, K_CONIF, K_SNOW, K_LAMP = range(1, 19)
Z, Y, X = np.ogrid[0:NZ, 0:NY, 0:NX]
yy, xx = np.mgrid[0:NY, 0:NX].astype(np.float32)

def smooth_noise(scale, amp, seed):
    r = np.random.default_rng(seed).standard_normal((NY, NX))
    n = nd.gaussian_filter(r, scale)
    return n / n.std() * amp

def put(mask, color, k, jitter=6):
    """mask: bool (NZ,NY,NX) or tuple of slices; color rgb; per-voxel jitter."""
    c = np.array(color, np.float32)
    n = mask.sum() if isinstance(mask, np.ndarray) else None
    j = rng.normal(0, jitter, (n, 1)) if n else 0
    occ[mask] = True
    rgb[mask] = np.clip(c + j, 0, 255).astype(np.uint8)
    kind[mask] = k

# ---------------------------------------------------------------- terrain
dx, dy = xx - PX, yy - PY
r = np.hypot(dx, dy * 0.85)
h = 15 + 16 * np.exp(-(r / 105) ** 2)
h += smooth_noise(14, 0.9, 1)
# 北側（y大）は市街地へ下る
north = np.clip((yy - 205) / 30, 0, 1)
h = h * (1 - north) + 10 * north
# 中央の台地（展望広場）を平らに
plat = np.clip((46 - np.hypot(dx, dy)) / 10, 0, 1)
h = h * (1 - plat) + 31 * plat
# レストハウス敷地を平らに
rest = (np.abs(xx - 144) < 40) & (np.abs(yy - 52) < 22)
h[rest] = 27
h = np.round(h).astype(int)
H0 = h.copy()

# paths (2D masks)
def seg_mask(pts, w):
    m = np.zeros((NY, NX), bool)
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        vx, vy = x1 - x0, y1 - y0; L2 = vx * vx + vy * vy
        t = np.clip(((xx - x0) * vx + (yy - y0) * vy) / L2, 0, 1)
        m |= np.hypot(xx - (x0 + t * vx), yy - (y0 + t * vy)) <= w
    return m
paths = (seg_mask([(144, 120), (144, 76)], 5) | seg_mask([(170, 144), (205, 150), (214, 170)], 3.5)
         | seg_mask([(118, 144), (85, 152), (62, 168)], 3.5) | seg_mask([(144, 168), (144, 196)], 4)
         | seg_mask([(200, 205), (225, 228), (232, 246)], 3))
plaza_r = np.hypot(dx, dy)
plaza = plaza_r <= 24
ring = (plaza_r > 24) & (plaza_r <= 26)
flower = (plaza_r > 26) & (plaza_r <= 30) & ~paths
deck = (np.abs(xx - 144) <= 30) & (yy >= 196) & (yy <= 206)

# city area
city = yy >= 236
roads = city & (((xx.astype(int) % 36) < 5) | ((yy.astype(int) - 236) % 26 < 4))

# vectorised terrain fill
terr = Z < H0[None]
soil_c = np.where(Z < 4, 0, 1)
put(terr & (Z < 4), (92, 88, 92), K_TERR, 5)
put(terr & (Z >= 4), (118, 84, 56), K_TERR, 7)
topz = H0 - 1
grassm = np.zeros((NZ, NY, NX), bool); grassm[topz, yy.astype(int), xx.astype(int)] = True
sub = np.zeros_like(grassm); sub[np.clip(topz - 1, 0, None), yy.astype(int), xx.astype(int)] = True
# 草（芝刈りの縞）
stripe = ((xx // 7) % 2 == 0) & plat.astype(bool)
gcol = np.zeros((NY, NX, 3), np.float32)
gcol[:] = (104, 158, 66)
gcol[stripe] = (118, 172, 74)
gcol += smooth_noise(6, 6, 3)[..., None] * np.array([0.6, 1, 0.4])
pasture = (xx >= 196) & (xx <= 270) & (yy >= 112) & (yy <= 222)
gcol[pasture] = gcol[pasture] * 0.95 + np.array([8, 2, -4])
lav = (xx >= 22) & (xx <= 92) & (yy >= 150) & (yy <= 222) & ~paths
def top_put(mask2d, colors, k):
    zz = topz[mask2d]; ys, xs = np.nonzero(mask2d)
    c = np.broadcast_to(np.asarray(colors, np.float32), (len(ys), 3)) if np.ndim(colors) == 1 else colors[mask2d]
    rgb[zz, ys, xs] = np.clip(c + rng.normal(0, 4, (len(ys), 1)), 0, 255).astype(np.uint8)
    kind[zz, ys, xs] = k
top_put(np.ones((NY, NX), bool), gcol, K_GRASS)
# 斜面の土のすじ
rgb[sub & terr] = (96, 130, 58)
path_c = (206, 198, 180)
top_put(paths & ~city, path_c, K_PATH)
tile = ((xx.astype(int) // 4 + yy.astype(int) // 4) % 2 == 0)
pc = np.zeros((NY, NX, 3), np.float32); pc[:] = (196, 192, 184); pc[tile] = (178, 174, 168)
# 放射状の目地
ang = np.arctan2(dy, dx)
pc[(np.abs(np.sin(ang * 8)) < 0.08) & (plaza_r > 6)] = (150, 146, 140)
top_put(plaza, pc, K_PATH)
top_put(ring, (112, 110, 108), K_PATH)
fc = np.zeros((NY, NX, 3), np.float32)
pal = np.array([(220, 60, 70), (245, 200, 60), (250, 250, 245), (200, 90, 170), (240, 130, 50)], np.float32)
fc[:] = pal[(rng.integers(0, 5, (NY, NX)))]
leafy = rng.random((NY, NX)) < 0.35
fc[leafy] = (70, 130, 60)
if not WINTER:
    top_put(flower, fc, K_FLOWER)
# city ground
top_put(city & ~roads, (150, 152, 150), K_CITY)
top_put(roads, (70, 72, 78), K_CITY)

# ---------------------------------------------------------------- helpers for objects
def ground(x, y): return int(H0[int(np.clip(y, 0, NY - 1)), int(np.clip(x, 0, NX - 1))])

def box(x0, x1, y0, y1, z0, z1, color, k, jit=4):
    sl = (slice(max(z0, 0), min(z1, NZ)), slice(max(y0, 0), min(y1, NY)), slice(max(x0, 0), min(x1, NX)))
    shp = occ[sl].shape
    if 0 in shp: return
    occ[sl] = True
    rgb[sl] = np.clip(np.array(color, np.float32) + rng.normal(0, jit, shp + (1,)), 0, 255).astype(np.uint8)
    kind[sl] = k

def sdf_region(cx, cy, cz, R):
    x0, x1 = max(int(cx - R), 0), min(int(cx + R) + 1, NX)
    y0, y1 = max(int(cy - R), 0), min(int(cy + R) + 1, NY)
    z0, z1 = max(int(cz - R), 0), min(int(cz + R) + 1, NZ)
    zz, yy_, xx_ = np.mgrid[z0:z1, y0:y1, x0:x1].astype(np.float32) + 0.5
    return (slice(z0, z1), slice(y0, y1), slice(x0, x1)), xx_, yy_, zz

def put_local(sl, m, color, k, jit=5):
    n = int(m.sum())
    if not n: return
    o = occ[sl]; r = rgb[sl]; kk = kind[sl]
    o[m] = True; kk[m] = k
    r[m] = np.clip(np.array(color, np.float32) + rng.normal(0, jit, (n, 1)), 0, 255).astype(np.uint8)

def capsule(p, a, b, r):
    px, py, pz = p; a = np.array(a, np.float32); b = np.array(b, np.float32); ba = b - a
    t = np.clip(((px - a[0]) * ba[0] + (py - a[1]) * ba[1] + (pz - a[2]) * ba[2]) / (ba @ ba), 0, 1)
    if np.ndim(r) == 0: rr = r
    else: rr = r[0] + (r[1] - r[0]) * t
    return np.sqrt((px - a[0] - t * ba[0]) ** 2 + (py - a[1] - t * ba[1]) ** 2 + (pz - a[2] - t * ba[2]) ** 2) - rr

def ellip(p, c, rad):
    return np.sqrt(((p[0] - c[0]) / rad[0]) ** 2 + ((p[1] - c[1]) / rad[1]) ** 2 + ((p[2] - c[2]) / rad[2]) ** 2) - 1

# ---------------------------------------------------------------- クラーク像
gz = 31
# 台座（御影石）: 3段 + 本体 + 笠石
box(PX - 11, PX + 12, PY - 11, PY + 12, gz, gz + 2, (120, 118, 116), K_PED)
box(PX - 9, PX + 10, PY - 9, PY + 10, gz + 2, gz + 4, (150, 147, 142), K_PED)
box(PX - 6, PX + 7, PY - 6, PY + 7, gz + 4, gz + 17, (178, 172, 162), K_PED, 6)
box(PX - 7, PX + 8, PY - 7, PY + 8, gz + 17, gz + 19, (160, 156, 150), K_PED)
# 正面（北）の銘板
box(PX - 4, PX + 5, PY + 7, PY + 8, gz + 8, gz + 14, (58, 52, 40), K_PED, 2)
box(PX - 3, PX + 4, PY + 7, PY + 8, gz + 10, gz + 12, (196, 160, 70), K_PED, 8)
z1 = gz + 19
sl, sx, sy, sz = sdf_region(PX, PY + 4, z1 + 20, 22)
p = (sx - PX, sy - PY, sz - z1)
bronze = (118, 100, 72); patina = (96, 132, 110)
legs = np.minimum(capsule(p, (-2.6, 0, 1), (-2.3, 0.3, 15), 2.2), capsule(p, (2.6, 0, 1), (2.3, 0.3, 15), 2.2))
shoes = np.minimum(ellip(p, (-2.7, 1.2, 0.8), (1.8, 3.0, 1.2)), ellip(p, (2.7, 1.0, 0.8), (1.8, 3.0, 1.2)))
# フロックコート（膝丈・裾広がり）
zc = p[2]; tt = np.clip((zc - 10) / 17, 0, 1)
rx = 6.6 - 1.3 * tt; ry = 4.7 - 0.9 * tt
coat = np.where((zc >= 10) & (zc <= 28), np.sqrt((p[0] / rx) ** 2 + ((p[1] + 0.3) / ry) ** 2) - 1, 9)
torso = ellip(p, (0, 0.2, 24), (5.6, 3.9, 6.2))
shoulders = capsule(p, (-5.4, 0, 27.6), (5.4, 0, 27.6), 2.5)
neck = capsule(p, (0, 0.3, 28), (0, 0.4, 31), 1.8)
head = ellip(p, (0, 0.5, 33.6), (2.9, 3.2, 3.4))
beard = ellip(p, (0, 2.3, 31.4), (2.5, 1.7, 2.6))
hair = ellip(p, (0, -0.2, 34.8), (3.1, 3.2, 2.6))
# 右腕を前方（北）へ掲げ、遠くを指さす
r_up = capsule(p, (5.6, 0.2, 27.4), (7.4, 5.8, 29.6), 1.75)
r_fore = capsule(p, (7.4, 5.8, 29.6), (8.4, 11.8, 32.6), (1.55, 1.3))
r_hand = ellip(p, (8.6, 13.2, 33.2), (1.4, 1.8, 1.4))
finger = capsule(p, (8.7, 13.8, 33.5), (9.0, 16.4, 34.6), 0.65)
cuff = capsule(p, (8.1, 10.8, 32.1), (8.4, 11.9, 32.6), 1.75)
# 左手は腰で書物を抱える
l_up = capsule(p, (-5.6, 0.2, 27.2), (-7.2, 1.4, 20.6), 1.75)
l_fore = capsule(p, (-7.2, 1.4, 20.6), (-5.0, 4.4, 18.6), 1.5)
book = (np.abs(p[0] + 4.6) < 2.6) & (np.abs(p[1] - 4.9) < 0.9) & (np.abs(p[2] - 19.2) < 2.0)
lapel = ellip(p, (0, 3.6, 25), (3.0, 0.9, 4.5))
body = np.minimum.reduce([legs, coat, torso, shoulders, neck, head, beard, hair, r_up, r_fore, r_hand, finger, cuff, l_up, l_fore, shoes, lapel]) <= 0
body |= book
# 緑青まじりのブロンズ
nz_ = np.random.default_rng(7).random(body.shape)
pat = nd.gaussian_filter(np.random.default_rng(8).random(body.shape), 1.5)
col = np.array(bronze, np.float32)[None] * np.ones((body.sum(), 1))
mix = np.clip((pat[body] - 0.48) * 6, 0, 1)[:, None]
col = col * (1 - mix) + np.array(patina, np.float32) * mix
full = np.zeros((NZ, NY, NX), bool); full[sl] = body
occ[full] = True; rgb[full] = np.clip(col + (nz_[body][:, None] - 0.5) * 12, 0, 255).astype(np.uint8); kind[full] = K_STATUE
# 書物と髭の色差
for m, c in ((book, (66, 56, 40)), ((beard <= 0) & body, (66, 60, 46))):
    f2 = np.zeros((NZ, NY, NX), bool); f2[sl] = m; rgb[f2] = c

# ---------------------------------------------------------------- 展望デッキ（北端）
for x in range(PX - 30, PX + 31):
    for y in range(196, 207):
        g = ground(x, y)
        box(x, x + 1, y, y + 1, g, g + 1, (150, 108, 70) if (x % 3) else (132, 94, 60), K_WOOD, 3)
for x in range(PX - 30, PX + 31, 4):
    g = ground(x, 206); box(x, x + 1, 206, 207, g + 1, g + 5, (110, 80, 52), K_WOOD, 2)
for x in range(PX - 30, PX + 31):
    g = ground(x, 206); box(x, x + 1, 206, 207, g + 4, g + 5, (125, 90, 58), K_WOOD, 2)

# ---------------------------------------------------------------- 街灯とベンチ
for i in range(8):
    a = i / 8 * 2 * math.pi + math.pi / 8
    x, y = int(PX + 33 * math.cos(a)), int(PY + 33 * math.sin(a))
    g = ground(x, y)
    box(x, x + 1, y, y + 1, g, g + 11, (40, 42, 46), K_LAMP, 2)
    box(x - 1, x + 2, y - 1, y + 2, g + 11, g + 13, (250, 246, 220), K_LAMP, 2)
    a2 = a + math.pi / 8
    bx, by = int(PX + 28.5 * math.cos(a2)), int(PY + 28.5 * math.sin(a2))
    if paths[by, bx]: continue
    gb = ground(bx, by)
    box(bx - 2, bx + 3, by - 1, by + 1, gb + 1, gb + 2, (150, 104, 64), K_WOOD, 3)
    box(bx - 2, bx - 1, by - 1, by + 1, gb, gb + 1, (60, 60, 64), K_WOOD, 2)
    box(bx + 2, bx + 3, by - 1, by + 1, gb, gb + 1, (60, 60, 64), K_WOOD, 2)

# 「大志の誓い」投函箱
g = ground(166, 128); box(165, 169, 127, 130, g, g + 5, (236, 234, 228), K_BLD, 3); box(165, 169, 127, 130, g + 5, g + 6, (180, 40, 40), K_ROOF, 3)

# ---------------------------------------------------------------- レストハウス
bx0, bx1, by0, by1, bz = 110, 179, 32, 70, 27
box(bx0, bx1, by0, by1, bz, bz + 14, (238, 236, 228), K_BLD, 4)
# 窓（全周）
for zw in (bz + 3, bz + 9):
    for x in range(bx0 + 3, bx1 - 3, 6):
        for yf in (by0, by1 - 1):
            box(x, x + 4, yf, yf + 1, zw, zw + 3, (62, 92, 124), K_BLD, 4)
    for y in range(by0 + 3, by1 - 3, 6):
        for xf in (bx0, bx1 - 1):
            box(xf, xf + 1, y, y + 4, zw, zw + 3, (62, 92, 124), K_BLD, 4)
# 正面（北）の入口とひさし
box(136, 153, by1 - 1, by1, bz, bz + 6, (90, 120, 150), K_BLD, 3)
box(132, 157, by1, by1 + 5, bz + 6, bz + 7, (120, 50, 42), K_ROOF, 3)
box(133, 134, by1 + 4, by1 + 5, bz, bz + 6, (230, 228, 220), K_BLD, 2); box(155, 156, by1 + 4, by1 + 5, bz, bz + 6, (230, 228, 220), K_BLD, 2)
# 寄棟屋根
rt = bz + 14
for y in range(by0 - 2, by1 + 2):
    for x in range(bx0 - 2, bx1 + 2):
        e = min(x - (bx0 - 2), (bx1 + 1) - x, y - (by0 - 2), (by1 + 1) - y)
        hh = min(int(e * 0.55) + 1, 10)
        c = (150, 58, 48) if (x + y) % 2 else (138, 52, 44)
        occ[rt:rt + hh, y, x] = True; rgb[rt:rt + hh, y, x] = c; kind[rt:rt + hh, y, x] = K_ROOF
# 煙突 & 看板
box(160, 164, 44, 48, rt, rt + 14, (170, 160, 150), K_BLD, 4)

# ---------------------------------------------------------------- 羊の放牧場
def fence_line(pts):
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        n = int(max(abs(x1 - x0), abs(y1 - y0)))
        for i in range(n + 1):
            x = int(round(x0 + (x1 - x0) * i / n)); y = int(round(y0 + (y1 - y0) * i / n))
            g = ground(x, y)
            if i % 4 == 0: box(x, x + 1, y, y + 1, g, g + 5, (236, 232, 222), K_WOOD, 3)
            box(x, x + 1, y, y + 1, g + 2, g + 3, (240, 236, 228), K_WOOD, 3)
            box(x, x + 1, y, y + 1, g + 4, g + 5, (240, 236, 228), K_WOOD, 3)
fence_line([(196, 112), (270, 112), (270, 222), (196, 222), (196, 172)])
fence_line([(196, 162), (196, 112)])
# 牧舎（赤い屋根）
g = ground(250, 200)
box(238, 262, 192, 212, g, g + 9, (176, 54, 42), K_BLD, 5)
for y in range(190, 214):
    for x in range(236, 264):
        e = min(y - 190, 213 - y); hh = min(e // 2 + 1, 6)
        occ[g + 9:g + 9 + hh, y, x] = True; rgb[g + 9:g + 9 + hh, y, x] = (70, 66, 64); kind[g + 9:g + 9 + hh, y, x] = K_ROOF
box(238, 262, 192, 193, g + 6, g + 7, (240, 236, 228), K_BLD, 2)
box(246, 254, 191, 192, g, g + 6, (240, 236, 228), K_BLD, 2)
if not WINTER:
    placed = []
    while len(placed) < 16:
        x, y = rng.uniform(204, 262), rng.uniform(120, 186)
        if any(math.hypot(x - a, y - b) < 9 for a, b in placed): continue
        placed.append((x, y))
        th = rng.uniform(0, 2 * math.pi); g = ground(x, y)
        s2, sx2, sy2, sz2 = sdf_region(x, y, g + 4, 7)
        ux, uy = math.cos(th), math.sin(th)
        lx, ly, lz = (sx2 - x) * ux + (sy2 - y) * uy, -(sx2 - x) * uy + (sy2 - y) * ux, sz2 - g
        wool = np.sqrt((lx / 3.6) ** 2 + (ly / 2.4) ** 2 + ((lz - 3.6) / 2.3) ** 2) <= 1
        headm = np.sqrt(((lx - 4.0) / 1.5) ** 2 + (ly / 1.1) ** 2 + ((lz - 4.6) / 1.3) ** 2) <= 1
        legsm = (lz < 2.2) & (lz >= 0) & ((np.abs(lx - 2) < 0.7) | (np.abs(lx + 2) < 0.7)) & (np.abs(np.abs(ly) - 1.2) < 0.6)
        put_local(s2, wool, (242, 238, 226), K_SHEEP, 6)
        put_local(s2, headm | legsm, (38, 34, 32), K_SHEEP, 3)

# ---------------------------------------------------------------- ラベンダー畑
if not WINTER:
    for y in range(152, 222, 4):
        for x in range(24, 92):
            if paths[y, x] or rng.random() < 0.08: continue
            g = ground(x, y); hh = 2 + (rng.random() < 0.5)
            box(x, x + 1, y, y + 2, g, g + 1, (80, 120, 70), K_LAV, 4)
            box(x, x + 1, y, y + 2, g + 1, g + hh, (146, 108, 196) if rng.random() < .6 else (122, 88, 178), K_LAV, 8)

# ---------------------------------------------------------------- 木（白樺・針葉樹）
rng = np.random.default_rng(2024)   # 季節で配置が変わらないよう固定
blocked = paths | plaza | ring | flower | deck | rest | pasture | lav | city
blocked = nd.binary_dilation(blocked, iterations=4)
blocked[:6] = blocked[-6:] = True; blocked[:, :6] = blocked[:, -6:] = True
trees = []
def try_tree(x, y, kindt):
    if blocked[int(y), int(x)]: return
    if any(math.hypot(x - a, y - b) < (9 if kindt == 'b' else 11) for a, b, _ in trees): return
    trees.append((x, y, kindt))
for _ in range(900):
    x, y = rng.uniform(8, 280), rng.uniform(8, 234)
    d = math.hypot(x - PX, y - PY)
    if d < 50: continue
    edge = min(x, 288 - x, y) < 40
    t = 'c' if (edge and rng.random() < 0.7) or (y < 30) else 'b'
    if rng.random() < (0.55 if edge else 0.18): try_tree(x, y, t)
for x, y, t in trees:
    g = ground(x, y); xi, yi = int(x), int(y)
    if t == 'b':
        th = int(rng.uniform(16, 25))
        for z in range(g, g + th):
            c = (236, 232, 222) if rng.random() > 0.18 else (46, 44, 42)
            box(xi, xi + 1, yi, yi + 1, z, z + 1, c, K_TRUNK, 3)
        # 枝
        for _ in range(4):
            zb = g + int(rng.uniform(th * 0.5, th)); ddx, ddy = rng.integers(-1, 2, 2)
            for k in range(1, 4): box(xi + ddx * k, xi + ddx * k + 1, yi + ddy * k, yi + ddy * k + 1, zb + k // 2, zb + k // 2 + 1, (200, 196, 188), K_TRUNK, 3)
        if not WINTER:
            for _ in range(5):
                cx, cy, cz = x + rng.normal(0, 2.2), y + rng.normal(0, 2.2), g + th - rng.uniform(1, 7)
                s2, a2, b2, c2 = sdf_region(cx, cy, cz, 6)
                m = (((a2 - cx) / 4.6) ** 2 + ((b2 - cy) / 4.6) ** 2 + ((c2 - cz) / 3.6) ** 2 <= 1) & (np.random.default_rng(int(cx * 99 + cy)).random(a2.shape) < 0.85)
                put_local(s2, m, (112, 168, 74) if rng.random() < .5 else (92, 148, 64), K_LEAF, 12)
    else:
        th = int(rng.uniform(20, 30))
        box(xi, xi + 1, yi, yi + 1, g, g + th, (84, 60, 44), K_TRUNK, 3)
        s2, a2, b2, c2 = sdf_region(x, y, g + th / 2 + 2, th / 2 + 6)
        rz = (c2 - g - 4) / (th - 2)
        rad = (1 - rz) * 7.5 * (0.75 + 0.25 * ((c2 - g) % 5) / 5)
        m = (np.hypot(a2 - x, b2 - y) <= rad) & (rz >= 0) & (rz <= 1)
        put_local(s2, m, (44, 92, 62), K_CONIF, 9)

# ---------------------------------------------------------------- 市街地と札幌ドーム
rng = np.random.default_rng(3030)
dcx, dcy, g = 96, 262, 10
s2, a2, b2, c2 = sdf_region(dcx, dcy, g + 6, 30)
dome = (((a2 - dcx) / 27) ** 2 + ((b2 - dcy) / 21) ** 2 + ((c2 - g + 2) / 14) ** 2 <= 1) & (c2 >= g)
put_local(s2, dome, (206, 210, 216), K_DOME, 5)
rib = dome & (np.abs(np.sin(np.arctan2(b2 - dcy, a2 - dcx) * 10)) < 0.12)
f2 = np.zeros((NZ, NY, NX), bool); f2[s2] = rib; rgb[f2] = (160, 166, 176)
f2[s2] = dome & (c2 > g + 10); rgb[f2] = (226, 230, 236)
dm = nd.binary_dilation(np.hypot((xx - dcx) / 27, (yy - dcy) / 21) <= 1.05, iterations=3)
for bx in range(0, NX, 36):
    for by in range(236, NY, 26):
        for sx_ in (5, 19):
            for sy_ in (4, 15):
                x0, y0 = bx + sx_, by + sy_
                w, d = int(rng.integers(8, 13)), int(rng.integers(7, 10))
                if x0 + w >= NX - 1 or y0 + d >= NY - 1 or dm[y0:y0 + d, x0:x0 + w].any(): continue
                hgt = int(rng.integers(5, 26 if bx > 150 else 16))
                base = (rng.choice([200, 186, 172, 214]),) * 3
                box(x0, x0 + w, y0, y0 + d, 10, 10 + hgt, base, K_CITY, 3)
                for z in range(12, 10 + hgt - 1, 3):
                    box(x0, x0 + w, y0, y0 + d, z, z + 1, (96, 124, 150), K_CITY, 6)
                    box(x0 + 1, x0 + w - 1, y0 + 1, y0 + d - 1, z, z + 1, base, K_CITY, 3)
                box(x0, x0 + w, y0, y0 + d, 10 + hgt, 11 + hgt, (120, 122, 128), K_CITY, 3)

# ---------------------------------------------------------------- 冬：雪
if WINTER:
    above = np.zeros_like(occ); above[:-1] = occ[1:]
    topexp = occ & ~above
    # 地面は雪に置き換え、構造物の上には1層積もらせる
    t_ground = topexp & np.isin(kind, [K_GRASS, K_FLOWER, K_TERR])
    rgb[t_ground] = (240, 243, 248); kind[t_ground] = K_SNOW
    t_path = topexp & (kind == K_PATH)
    rgb[t_path] = (214, 216, 222)
    cap = np.zeros_like(occ)
    src = topexp & np.isin(kind, [K_STATUE, K_PED, K_ROOF, K_BLD, K_CONIF, K_WOOD, K_LAMP, K_CITY, K_DOME, K_TRUNK])
    cap[1:] = src[:-1]
    cap &= ~occ
    put(cap, (244, 246, 250), K_SNOW, 3)
    # 地面の吹きだまり
    drift = smooth_noise(5, 1, 11) > 0.9
    d3 = np.zeros_like(occ); d3[topz + 1, yy.astype(int), xx.astype(int)] = drift & ~paths & ~plaza & ~city
    d3 &= ~occ
    put(d3, (246, 248, 252), K_SNOW, 2)

np.save(f'occ_{VAR}.npy', occ); np.save(f'rgb_{VAR}.npy', rgb); np.save(f'kind_{VAR}.npy', kind)
print(VAR, 'voxels', int(occ.sum()), 'trees', len(trees))
