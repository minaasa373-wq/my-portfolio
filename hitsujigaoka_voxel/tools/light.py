"""日照（太陽光＋影＋AO）を焼き込み、スライス画像を作る。 usage: python3 light.py summer|winter"""
import numpy as np, sys
from scipy import ndimage as nd
VAR = sys.argv[1] if len(sys.argv) > 1 else 'summer'
occ = np.load(f'occ_{VAR}.npy'); rgb = np.load(f'rgb_{VAR}.npy').astype(np.float32)
NZ, NY, NX = occ.shape
of = occ.astype(np.float32)
# 法線
b = nd.gaussian_filter(of, 1.3)
gz, gy, gx = np.gradient(b); del b
n = np.stack([-gx, -gy, -gz], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-6
# 太陽：南西の高い位置（北海道の初夏の午後）
sun = np.array([-0.30, -0.42, 0.86]); sun /= np.linalg.norm(sun)
lam = np.clip(n @ sun, 0, 1); 
above = np.zeros_like(occ); above[:-1] = occ[1:]
top = occ & ~above
lam = np.where(top, np.maximum(lam, 0.55), lam)   # 上面は必ず日が当たる
# 影：太陽方向へレイマーチ
d = sun / sun[2]
shadow = np.zeros_like(occ)
for k in range(1, NZ):
    sx, sy = int(round(k * d[0])), int(round(k * d[1]))
    src = np.zeros_like(occ)
    # voxel v は v + k*d が埋まっていれば影
    zs = slice(0, NZ - k)
    ys_dst = slice(max(0, -sy), NY - max(0, sy)); ys_src = slice(max(0, sy), NY - max(0, -sy))
    xs_dst = slice(max(0, -sx), NX - max(0, sx)); xs_src = slice(max(0, sx), NX - max(0, -sx))
    shadow[zs, ys_dst, xs_dst] |= occ[k:, ys_src, xs_src]
shadow = nd.uniform_filter(shadow.astype(np.float32), 2)  # 影のふちを少し柔らかく
# AO（周囲の詰まり具合）
ao_b = nd.gaussian_filter(of, 2.5)
ao = np.zeros_like(ao_b); ao[:-1] = ao_b[1:]
aof = np.clip(1.15 - 0.9 * np.clip(ao - 0.15, 0, 1), 0.45, 1.0)
light = (0.52 + 0.62 * lam * (1 - 0.85 * shadow)) * aof + 0.06 * np.clip(n[..., 2], 0, 1)
col = np.clip(rgb * light[..., None], 0, 255)
# 見える面（上面・スライス外周）の色を内側へ押し出す
out = np.zeros((NZ, NY, NX, 4), np.uint8)
for z in range(NZ):
    o = occ[z]
    if not o.any(): continue
    vis = (o & ~nd.binary_erosion(o)) | top[z]
    c = col[z].copy()
    hid = o & ~vis
    if hid.any() and vis.any():
        _, (ii, jj) = nd.distance_transform_edt(~vis, return_indices=True)
        c[hid] = c[ii[hid], jj[hid]]
    out[z, ..., :3] = c.astype(np.uint8); out[z, ..., 3] = o * 255
np.save(f'rgba_{VAR}.npy', out)
print(VAR, 'lit')
