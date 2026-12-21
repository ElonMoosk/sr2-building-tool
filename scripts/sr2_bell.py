import sys,os,numpy as np,xml.etree.ElementTree as E
from pathlib import Path
from functools import lru_cache
from craftlib import rotation_matrix
def R(e):return np.array(rotation_matrix(e))
def v(s):return np.fromstring(s,sep=',')
game=Path(os.environ.get('SR2_DATA','D:/steam/steamapps/common/SimpleRockets2/SimpleRockets2_Data'))
@lru_cache(None)
def native():
 deps=Path(os.environ.get('SR2_DEPS') or Path(__file__).resolve().parent.parent/'deps')
 if deps.is_dir() and str(deps) not in sys.path: sys.path.append(str(deps))
 import UnityPy
 from UnityPy.helpers.MeshHelper import MeshHandler
 path=game/'resources.assets'
 blob=path.read_bytes()
 def tag(prefix):
  i=blob.index(prefix);return E.fromstring(blob[i:blob.index(b'/>',i)+2])
 sub={k:float(tag(('<SubType id="'+k+'"').encode()).get('baseScale')) for k in ('Electric','Staged2')}
 bell=tag(b'<RocketNozzle id="Bell"')
 env=UnityPy.load(str(path))
 gos={o.peek_name():o for o in env.objects if o.type.name=='GameObject' and o.peek_name() in ['Chamber_Liquid','Nozzle_Base','Extension_Bell']}
 def component(name):
  go=gos[name].read()
  for link in go.m_Component:
   ptr=link.component
   if ptr.type.name=='Transform':
    scale=ptr.read().m_LocalScale
   if ptr.type.name=='MeshFilter':mesh=ptr.read().m_Mesh
   if ptr.type.name=='MonoBehaviour':
    raw=ptr.deref().get_raw_data()
    if len(raw)==56:bottom,top=np.frombuffer(raw[32:],'<f4')[[1,5]]
  return (float(top-bottom)*scale.z,mesh)
 chamber,_=component('Chamber_Liquid');base,_=component('Nozzle_Base')
 _,mesh=component('Extension_Bell')
 handler=MeshHandler(mesh.read());handler.process()
 points=np.array(handler.m_Vertices)
 radii=np.linalg.norm(points[:,[0,2]],axis=1)
 assert np.allclose([radii.min(),radii.max()],[.95,1])
 print('Bell parameters',chamber,base,sub,len(points))
 return chamber,base,sub,bell,points,list(handler.get_triangles())[0]
def nozzle(a,style='metal'):
 e=a.find('RocketEngine')
 if e is None or e.get('engineSubTypeId') not in ('Electric','Staged2') or e.get('nozzleTypeId','Bell')!='Bell':return
 chamber,base,k,bell,verts,tris=native()
 scale=k[e.get("engineSubTypeId")]*float(e.get('size','1'))
 length=float(bell.get('extensionMin'))+float(e.get('nozzleSize','1'))*(float(bell.get('extensionMax'))-float(bell.get('extensionMin')))
 throat=float(bell.get('nozzleRadius'));rim=throat+length*float(bell.get('extensionRadius'))
 pos=v(a.get('position'));A=R(v(a.get('rotation')))@np.diag(v(a.find('Config').get('partScale','1,1,1')))
 start=chamber+base-float(bell.get('extensionOverlap'))
 print(a.get('id'),'rim',np.round(pos-A[:,1]*(start+length)*scale,4),'nominal radius',round(rim*scale,4),'axial length',round(length*scale,4))
 if style=='hide':return
 points=verts.copy()
 t=(points[:,1]+1)/2
 # Approximate the procedural curve; preserve the native ring topology.
 points[:,[0,2]]*=(rim-(rim-throat)*t*t)[:,None]
 points[:,1]=-start-length*(1-t)
 world=points@(A*scale).T+pos
 for face in np.array(tris).reshape(-1,3):
  rr=np.linalg.norm(verts[face][:,[0,2]],axis=1)
  color=[202,207,211] if np.ptp(rr)>.02 else ([126,133,142] if rr.mean()<.98 else [167,172,174])
  yield world[face],np.array(color)
