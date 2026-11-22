import numpy as np, json
from PIL import Image
from scipy import ndimage as nd
def load(k):
    a=np.asarray(Image.open(f'v_{k}.png')).astype(np.float32)
    return a[:,:,:3], a[:,:,3]>0
F,Fm=load('front'); B,Bm=load('rear'); L,Lm=load('side'); R,Rm=load('sideR')
occ=np.load('occ.npy'); NZ,NY,NX=occ.shape
# images remapped into grid coords: [v, iy] for sides, [v, ix] for front/back
def remap(img,msk,idx_map,n):
    out=np.zeros((512,n,3),np.float32); m=np.zeros((512,n),bool)
    src=idx_map(np.arange(n)); ok=(src>=0)&(src<img.shape[1])
    out[:,ok]=img[:,src[ok]]; m[:,ok]=msk[:,src[ok]]
    return out,m
Fg,Fgm=F,Fm
Bg,Bgm=remap(B,Bm,lambda ix:330-ix,NX)
Lg,Lgm=remap(L,Lm,lambda iy:iy-25,NY)
Rg,Rgm=remap(R,Rm,lambda iy:246-iy,NY)
of=occ.astype(np.float32)
blur=nd.gaussian_filter(of,1.6)
gz,gy,gx=np.gradient(blur)
del blur
nz,ny_w,nx_w=-gz,gy,-gx   # world: +z up (z index up), +y front (iy decreasing), +x left-of-mech (ix up)
nrm=np.sqrt(nz**2+ny_w**2+nx_w**2)+1e-6
nz/=nrm; ny_w/=nrm; nx_w/=nrm
ao=nd.gaussian_filter(of,4.0)
# surface (with 2-voxel shell)
er=nd.binary_erosion(occ,iterations=1)
shell=occ&~er
DV=4
out=np.zeros((NZ,NY,NX,4),np.uint8)
iyv=np.arange(NY)[:,None]; ixv=np.arange(NX)[None,:]
for z in range(NZ):
    o=occ[z]
    if not o.any(): continue
    v=511-z
    big=10**6
    # first hits
    fF=np.where(o.any(0),o.argmax(0),big)[None,:]          # from front (iy=0)
    fB=np.where(o.any(0),NY-1-o[::-1].argmax(0),-big)[None,:]
    fR=np.where(o.any(1),o.argmax(1),big)[:,None]          # from ix=0 (mech right, -x)
    fL=np.where(o.any(1),NX-1-o[:,::-1].argmax(1),-big)[:,None]
    visF=(iyv-fF<=DV)&o&Fgm[v][None,:]
    visB=(fB-iyv<=DV)&o&Bgm[v][None,:]
    visR=(ixv-fR<=DV)&o&Rgm[v][:,None]
    visL=(fL-ixv<=DV)&o&Lgm[v][:,None]
    base=0.12
    wF=visF*(np.maximum(0,ny_w[z])+base)
    wB=visB*(np.maximum(0,-ny_w[z])+base)
    wL=visL*(np.maximum(0,nx_w[z])+base)
    wR=visR*(np.maximum(0,-nx_w[z])+base)
    # sharpen the blend so seams are short
    wF,wB,wL,wR=[w**2 for w in (wF,wB,wL,wR)]
    col=(wF[...,None]*Fg[v][None,:,:]+wB[...,None]*Bg[v][None,:,:]
         +wL[...,None]*Lg[v][:,None,:]+wR[...,None]*Rg[v][:,None,:])
    ws=wF+wB+wL+wR
    has=ws>1e-6
    col[has]/=ws[has][:,None]
    # fallback for voxels hidden from every view: project front/back (then sides) ignoring occlusion
    need=o&~has
    if need.any():
        mF=Fgm[v][None,:]&o; mB=Bgm[v][None,:]&o
        gF=mF*(np.maximum(0,ny_w[z])+0.3); gB=mB*(np.maximum(0,-ny_w[z])+0.3)
        gL=(Lgm[v][:,None]&o)*np.maximum(0,nx_w[z])*0.5; gR=(Rgm[v][:,None]&o)*np.maximum(0,-nx_w[z])*0.5
        c2=(gF[...,None]*Fg[v][None,:,:]+gB[...,None]*Bg[v][None,:,:]+gL[...,None]*Lg[v][:,None,:]+gR[...,None]*Rg[v][:,None,:])
        g=gF+gB+gL+gR; ok=need&(g>1e-6)
        col[ok]=c2[ok]/g[ok][:,None]
        has2=has|ok; need2=o&~has2
        if need2.any() and has2.any():
            _,(ii,jj)=nd.distance_transform_edt(~has2,return_indices=True)
            col[need2]=col[ii[need2],jj[need2]]
    # shading: AO + top light
    a=ao[z]
    shade=1.0-0.55*np.clip(a-0.45,0,0.55)
    shade*=1.0+0.10*np.clip(nz[z],0,1)
    col*=shade[...,None]
    col=np.clip(col,0,255)
    # 2D slice rim keeps its projected colour; it is extruded inward so the band
    # of each slice that shows between layers at low pitch is the surface colour.
    rim=o&~nd.binary_erosion(o)
    top=o&~(occ[z+1] if z+1<NZ else np.zeros_like(o))
    keep=rim|top
    rgb=col.copy()
    inner=o&~keep
    if inner.any() and rim.any():
        dist,(ii,jj)=nd.distance_transform_edt(~rim,return_indices=True)
        ext=col[ii,jj]
        sw=rim.astype(np.float32); done=dist<=7.5
        fill=ext.copy()
        for sg in (3,9,27):
            den=nd.gaussian_filter(sw,sg)
            good=(den>0.03)&~done
            if good.any():
                num=np.stack([nd.gaussian_filter(col[...,k]*sw,sg) for k in range(3)],-1)
                fill[good]=num[good]/den[good][:,None]*0.9; done|=good
        rgb[inner]=fill[inner]
    out[z,...,:3]=rgb.astype(np.uint8)
    out[z,...,3]=o*255
np.save('rgba.npy',out)
print('done')
