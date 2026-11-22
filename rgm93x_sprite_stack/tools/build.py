import numpy as np, sys
from PIL import Image
from scipy import ndimage as nd

def load(k):
    a=np.asarray(Image.open(f'v_{k}.png')).astype(np.float32)
    return a[:,:,:3], a[:,:,3]>0
F,Fm=load('front'); B,Bm=load('rear'); L,Lm=load('side'); R,Rm=load('sideR')
lab,n=nd.label(Fm)
for i in range(1,n+1):
    ys,xs=np.nonzero(lab==i)
    if xs.max()<50 and ys.max()<110: Fm[lab==i]=False
np.save('Fm.npy',Fm)

NZ,NY,NX=512,256,335
CX=168
SE=3.0; CAP=2.2; MATCH=float(sys.argv[1]) if len(sys.argv)>1 else 1.6

def runs(row):
    r=[];s=None
    for i,v in enumerate(list(row)+[False]):
        if v and s is None: s=i
        if not v and s is not None: r.append((s,i-1)); s=None
    return r

def remapY(img,msk,f):
    o=np.zeros((512,NY,3),np.float32); m=np.zeros((512,NY),bool)
    src=f(np.arange(NY)); ok=(src>=0)&(src<img.shape[1])
    o[:,ok]=img[:,src[ok]]; m[:,ok]=msk[:,src[ok]]; return o,m
LY,LmY=remapY(L,Lm,lambda iy:iy-25)
RY,RmY=remapY(R,Rm,lambda iy:246-iy)
# vertically smoothed colours for run descriptors
def vsmooth(img,msk,r=4):
    w=nd.uniform_filter1d(msk.astype(np.float32),2*r+1,axis=0)
    c=nd.uniform_filter1d(img*msk[...,None],2*r+1,axis=0)
    return c/np.maximum(w,1e-3)[...,None]
Fs=vsmooth(F,Fm); LYs=vsmooth(LY,LmY); RYs=vsmooth(RY,RmY)

def desc(row,r):
    seg=row[r[0]:r[1]+1]
    lum=seg.mean(1)
    # mean colour + fraction dark/bright/blue/orange
    dark=(lum<90).mean(); bright=(lum>175).mean()
    blue=((seg[:,2]-seg[:,0])>18).mean(); orange=((seg[:,0]-seg[:,2])>70).mean()
    return np.array([*(seg.mean(0)/255), dark, bright, blue, orange])

def side_row(SM,v):
    # borrow the nearest populated row below (antenna tips etc.)
    for dv in range(0,30):
        if v+dv<512 and SM[v+dv].any(): return v+dv
    return v

ixs=np.arange(NX)[None,:]; iys=np.arange(NY)[:,None]
occ=np.zeros((NZ,NY,NX),bool)
for z in range(NZ):
    v=511-z
    fr=runs(Fm[v])
    if not fr: continue
    sl=np.zeros((NY,NX),bool)
    for half,SM,SC in ((0,RmY,RYs),(1,LmY,LYs)):
        vv=side_row(SM,v)
        sr=runs(SM[vv])
        if not sr: continue
        # front runs restricted to this half
        frh=[(x0,x1,max(x0,CX) if half else x0, x1 if half else min(x1,CX-1)) for x0,x1 in fr]
        frh=[t for t in frh if t[2]<=t[3]]
        if not frh: continue
        pairs=[(i,j) for i in range(len(frh)) for j in range(len(sr))]
        if len(frh)>1 and len(sr)>1:
            fd=[desc(Fs[v],(t[2],t[3])) for t in frh]
            sd=[desc(SC[vv],r) for r in sr]
            D=np.array([[np.abs(a-b).sum() for b in sd] for a in fd])
            keep=set()
            for i in range(len(frh)):
                j=D[i].argmin(); keep|={(i,jj) for jj in range(len(sr)) if D[i,jj]<=D[i,j]*MATCH}
            for j in range(len(sr)):
                i=D[:,j].argmin(); keep.add((i,j))
            pairs=sorted(keep)
        for i,j in pairs:
            x0,x1,lo,hi=frh[i]; y0,y1=sr[j]
            cx=(x0+x1)/2; a=(x1-x0)/2+0.5
            cy=(y0+y1)/2; b=min((y1-y0)/2+0.5,max(CAP*a,6.0))
            # wide cross-sections (torso/shoulders) get rounder, narrow parts stay boxy
            n=float(np.interp(a,[35,110],[3.2,2.1]))
            sub=np.abs((ixs[:,lo:hi+1]-cx)/a)**n+np.abs((iys-cy)/b)**n<=1.0
            sl[:,lo:hi+1]|=sub
    occ[z]=sl
print('voxels',occ.sum())
np.save('occ.npy',occ)
