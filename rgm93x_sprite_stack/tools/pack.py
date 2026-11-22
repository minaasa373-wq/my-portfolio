import numpy as np, json, os
from PIL import Image
out=np.load('rgba.npy'); NZ,NY,NX,_=out.shape
PX,PY=168,130   # pivot (x=0,y=0)
W=4096; pad=1
items=[]
for z in range(NZ):
    a=out[z,...,3]>0
    if not a.any(): items.append(None); continue
    ys,xs=np.nonzero(a)
    y0,y1,x0,x1=ys.min(),ys.max(),xs.min(),xs.max()
    items.append((z,x0,y0,x1-x0+1,y1-y0+1))
first=next(i for i,t in enumerate(items) if t); last=max(i for i,t in enumerate(items) if t)
items=items[first:last+1]
# shelf pack, sort by height
order=sorted([t for t in items if t],key=lambda t:-t[4])
pos={}; x=y=0; sh=0
for (z,x0,y0,w,h) in order:
    if x+w+pad>W: x=0; y+=sh+pad; sh=0
    pos[z]=(x,y); x+=w+pad; sh=max(sh,h)
H=y+sh
atlas=np.zeros((H,W,4),np.uint8)
meta=[]
for t in items:
    if t is None: meta.append(None); continue
    z,x0,y0,w,h=t; px,py=pos[z]
    atlas[py:py+h,px:px+w]=out[z,y0:y0+h,x0:x0+w]
    # sx,sy,w,h, offset of slice top-left relative to pivot (in x / depth)
    meta.append([int(px),int(py),int(w),int(h),int(x0-PX),int(y0-PY)])
im=Image.fromarray(atlas)
im.save('atlas.webp',lossless=True,quality=100,method=6)
json.dump({'layers':meta,'z0':first},open('meta.json','w'),separators=(',',':'))
print('atlas',W,H,'layers',len(meta),os.path.getsize('atlas.webp'),'bytes')
