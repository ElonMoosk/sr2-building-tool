"""Juno adaptive section vertices. Local frame first, world pose last."""
import numpy as np

def vec(s):return np.fromstring(s,sep=',')
def modified(f):
 return 'clampDistances' in f.attrib or f.get('deformations','0,0,0')!='0,0,0'

def local_rings(f,steps=None):
 bottom,top,off=[vec(f.get(k)) for k in ('bottomScale','topScale','offset')]
 pinch_top,slant,pinch_bottom=vec(f.get('deformations','0,0,0'))
 bounds=vec(f.get('clampDistances','-1,1,-1,1,-1,1,-1,1')).reshape(2,4)
 corners=vec(f.get('cornerRadiuses','1,1,1,1,1,1,1,1')).reshape(2,4)
 # -X+Z, +X+Z, +X-Z, -X-Z
 signs=np.array([[-1,1],[1,1],[1,-1],[-1,-1]])
 if corners.any():
  angles=np.linspace(np.pi,-np.pi,65)[:-1]
  circle=np.column_stack((np.cos(angles),np.sin(angles)))
  square=circle/np.abs(circle).max(axis=1,keepdims=True)
  quad=np.arange(64)//16
 else:
  square=signs.astype(float);quad=np.arange(4)
 if steps is None:steps=8 if np.any(bounds[0]!=bounds[1]) or pinch_top!=pinch_bottom or np.any(corners[0]!=corners[1]) else 1
 for u in np.linspace(0,1,steps+1):
  rad=(u*corners[0]+(1-u)*corners[1])[quad,None]
  center=signs[quad]*(1-rad)
  delta=square-center
  mask=np.all(delta*signs[quad]>=0,axis=1)
  rounded=center+delta*rad/np.maximum(np.linalg.norm(delta,axis=1,keepdims=True),1e-12)
  x,z=np.where(mask[:,None],rounded,square).T
  weight=(1-z)*.5
  dy=2*off[1]*max(0,slant)*u*weight
  x=x*(1-np.clip((1-u)*pinch_bottom+u*pinch_top,0,1)*weight)
  lo,hi,near,far=u*bounds[0]+(1-u)*bounds[1]
  w,d=bottom*(1-u)+top*u
  yield np.column_stack((w*np.clip(x,lo,hi),-dy,d*np.clip(z,near,far)))+(2*u-1)*off

def world_rings(f,A,pos):
 return [ring@A.T+pos for ring in local_rings(f)]

def polygons(f,A,pos,col,inlet=False):
 rings=world_rings(f,A,pos)
 def tri(a,b,c):
  cross=np.cross(b-a,c-a)
  if cross@cross>1e-20:yield np.array([a,b,c]),col
 if inlet:
  import copy
  inner=copy.deepcopy(f)
  for key in ['bottomScale','topScale']:
   inner.set(key,','.join(map(str,.965*vec(f.get(key)))))
  inside=world_rings(inner,A,pos)
  for L,H in [(rings[0],inside[0]),(rings[-1],inside[-1]),*zip(inside,inside[1:])]:
   for j in range(len(L)):
    yield from tri(L[j-1],L[j],H[j])
    yield from tri(L[j-1],H[j],H[j-1])
 for ring in ([] if inlet else (rings[0],rings[-1])):
  center=ring.mean(0)
  for a,b in zip(np.roll(ring,1,axis=0),ring):yield from tri(center,a,b)
 for L,H in zip(rings,rings[1:]):
  for j in range(len(L)):
   yield from tri(L[j-1],L[j],H[j])
   yield from tri(L[j-1],H[j],H[j-1])
