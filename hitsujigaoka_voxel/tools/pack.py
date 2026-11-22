import numpy as np, json, os, sys
from PIL import Image
VAR = sys.argv[1] if len(sys.argv) > 1 else 'summer'
out = np.load(f'rgba_{VAR}.npy'); NZ, NY, NX, _ = out.shape
PX, PY = 144, 144; W = 4096; pad = 1
items = []
for z in range(NZ):
    a = out[z, ..., 3] > 0
    if not a.any(): items.append(None); continue
    ys, xs = np.nonzero(a)
    items.append((z, xs.min(), ys.min(), xs.max() - xs.min() + 1, ys.max() - ys.min() + 1))
last = max(i for i, t in enumerate(items) if t); items = items[:last + 1]
order = sorted([t for t in items if t], key=lambda t: -t[4])
pos = {}; x = y = sh = 0
for (z, x0, y0, w, h) in order:
    if x + w + pad > W: x = 0; y += sh + pad; sh = 0
    pos[z] = (x, y); x += w + pad; sh = max(sh, h)
atlas = np.zeros((y + sh, W, 4), np.uint8); meta = []
for t in items:
    if t is None: meta.append(None); continue
    z, x0, y0, w, h = t; px, py = pos[z]
    atlas[py:py + h, px:px + w] = out[z, y0:y0 + h, x0:x0 + w]
    meta.append([int(px), int(py), int(w), int(h), int(x0 - PX), int(y0 - PY)])
Image.fromarray(atlas).save(f'atlas_{VAR}.webp', lossless=True, quality=100, method=6)
json.dump({'layers': meta}, open(f'meta_{VAR}.json', 'w'), separators=(',', ':'))
print(VAR, 'atlas', W, atlas.shape[0], 'layers', len(meta), os.path.getsize(f'atlas_{VAR}.webp'))
