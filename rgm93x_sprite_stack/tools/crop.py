from PIL import Image
import numpy as np
from scipy import ndimage as nd
im=np.asarray(Image.open('sheet.png').convert('RGB')).astype(int)
boxes={'front':(200,535),'side':(572,785),'rear':(848,1165),'sideR':(1198,1445)}
for k,(x0,x1) in boxes.items():
  c=im[0:512,x0:x1]
  bgish=(c.min(2)>228)&((c.max(2)-c.min(2))<14)
  lab,n=nd.label(bgish)
  border=set(np.unique(np.concatenate([lab[0],lab[-1],lab[:,0],lab[:,-1]])))-{0}
  bg=np.isin(lab,list(border))
  m=~bg
  m=nd.binary_opening(m,iterations=1)
  lab2,n2=nd.label(m); sizes=nd.sum(m,lab2,range(1,n2+1))
  keep=[i+1 for i,s in enumerate(sizes) if s>150]
  m=np.isin(lab2,keep)
  ys,xs=np.nonzero(m)
  print(k, 'bbox x',xs.min()+x0,xs.max()+x0,'y',ys.min(),ys.max(), 'comps',len(keep))
  rgba=np.dstack([c,m*255]).astype(np.uint8)
  Image.fromarray(rgba).save(f'v_{k}.png')
