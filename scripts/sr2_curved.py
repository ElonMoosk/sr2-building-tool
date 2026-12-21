import numpy as np
def curved(a,rot,pos,col):
 kind=a.get('partType')
 if kind=='Ball1':
  g=a.find('GenericPart')
  radius=.25*float(g.get('scale','1') if g is not None else 1)
  start,end=-np.pi/2,np.pi/2
  def ring(t):return radius*np.column_stack([cx*np.cos(t),np.full_like(cx,np.sin(t)),cz*np.cos(t)])
 elif kind=='NoseCone1' and a.get('style')=='NoseCone-Round-2':
  f=a.find('Fuselage');off=np.fromstring(f.get('offset'),sep=',')
  b,t=[np.fromstring(f.get(k),sep=',') for k in ('bottomScale','topScale')]
  if np.max(b)<np.max(t):off=-off;b,t=t,b
  start,end=0,np.pi/2
  def ring(theta):
   w,d=t+(b-t)*np.cos(theta)
   return np.column_stack([w*cx,np.zeros_like(cx),d*cz])+(2*np.sin(theta)-1)*off
 else:return None
 u=np.arange(48)*np.pi/24;cx,cz=np.sin(u),np.cos(u)
 rings=[ring(t)@rot.T+pos for t in np.linspace(start,end,33 if kind=='Ball1' else 17)]
 def mesh():
  if kind!='Ball1':yield rings[0],col
  for A,B in zip(rings,rings[1:]):
   for i in range(len(A)):
    face=np.array([A[i-1],A[i],B[i],B[i-1]])
    if np.linalg.norm(face[0]-face[1])<1e-7:face=face[1:]
    if np.linalg.norm(face[-1]-face[-2])<1e-7:face=face[:-1]
    if len(face)>=3:yield face,col
 return mesh()
