"""Read-only Juno solid/row screening. See references/full-geometry.md."""
import argparse,csv,itertools
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from sr2_adaptive import local_rings

def rotation(e):
    a,b,c=np.radians(e)
    x,y,z=np.cos([a,b,c])
    i,j,k=np.sin([a,b,c])
    return np.array([[y,0,j],[0,1,0],[-j,0,y]])@[[1,0,0],[0,x,-i],[0,i,x]]@[[z,-k,0],[k,z,0],[0,0,1]]

def candidates(c,r,tol):
    lo,hi=c-r-tol,c+r+tol
    order=lo[:,2].argsort()
    z=lo[order,2]
    for k,i in enumerate(order):
        js=order[k+1:z.searchsorted(hi[i,2],side='right')]
        for j in js[((lo[js,:2]<=hi[i,:2])&(hi[js,:2]>=lo[i,:2])).all(1)]:
            yield i,j

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('xml',type=Path)
    ap.add_argument('-o',required=True,type=Path)
    ap.add_argument('--tol',type=float,required=True)
    ap.add_argument('--row',action='append',default=[],help='ordered IDs e.g. 11,12,13')
    ap.add_argument('--direction',type=float,nargs=3,help='expected row direction in world space')
    args=ap.parse_args()
    if args.tol<=0 or args.o.suffix.lower()!='.csv' or args.o.resolve()==args.xml.resolve():
        ap.error('Use positive tolerance and a separate CSV.')
    parts=list(ET.parse(args.xml).iter('Part'))
    ids=[int(a.get('id')) for a in parts]
    if len(ids)!=len(set(ids)):ap.error('duplicate IDs: audit each assembly separately')
    ix={i:j for j,i in enumerate(ids)}
    v=lambda s:np.fromstring(s,sep=',')
    p=np.array([v(a.get('position','0,0,0')) for a in parts])
    A=np.array([rotation(v(a.get('rotation','0,0,0'))) for a in parts])
    c=p.copy();h=np.zeros_like(c)
    for k,a in enumerate(parts):
        f=a.find('Fuselage')
        if f is None or a.get('partType')!='Fuselage1':continue
        cfg=a.find('Config')
        s=v(cfg.get('partScale','1,1,1')) if cfg is not None else np.ones(3)
        q=np.vstack(list(local_rings(f)))*s
        l,u=q.min(0),q.max(0)
        c[k]+=A[k]@((l+u)/2)
        h[k]=(u-l)/2
    solid=np.flatnonzero((h>0).all(1))
    cnt=np.zeros(len(ids),int);deep=np.zeros(len(ids))
    hits=np.zeros((len(ids),6,9),bool)
    samples=np.array([np.roll(np.array([[sign,x,y] for x in (-.73,0,.73) for y in (-.73,0,.73)]),axis,axis=1)
                      for axis in range(3) for sign in (1,-1)])
    r=np.einsum('ijk,ik->ij',abs(A),h)
    it=candidates(c[solid],r[solid],args.tol)
    while batch:=list(itertools.islice(it,8192)):
        a,b=solid[np.array(batch).T]
        U,V=A[a].transpose(0,2,1),A[b].transpose(0,2,1)
        cross=np.cross(U[:,:,None,:],V[:,None,:,:]).reshape(-1,9,3)
        length=np.linalg.norm(cross,axis=2)
        axes=np.concatenate((U,V,cross/np.maximum(length[:,:,None],1e-10)),axis=1)
        dot=lambda x:np.einsum('ijk,ik->ij',axes,x)
        gap=abs(dot(c[a]-c[b]))
        for k in (a,b):
            gap-=np.einsum('ijk,ik->ij',abs(axes@A[k]),h[k])
        gap[:,6:][length<1e-8]=-np.inf
        gap=gap.max(1);ok=gap<=args.tol
        for i,j in [(a[ok],b[ok]),(b[ok],a[ok])]:
            np.add.at(cnt,i,1);np.maximum.at(deep,i,-gap[ok])
            local=(samples.reshape(1,54,3)*h[i,None,:])@A[i].transpose(0,2,1)
            q=(local+(c[i]-c[j])[:,None,:])@A[j]
            np.logical_or.at(hits,i,(abs(q)<=h[j,None,:]+args.tol).all(2).reshape(-1,6,9))
    with args.o.open('w',newline='',encoding='utf-8-sig') as f:
        out=csv.writer(f)
        out.writerow(['id','type','scope','obb_neighbors','max_overlap','+X','-X','+Y','-Y','+Z','-Z'])
        for k,a in enumerate(parts):
            row=[ids[k],a.get('partType')]
            if (h[k]>0).all():out.writerow(row+['OBB',cnt[k],deep[k],*hits[k].sum(1)])
            else:out.writerow(row+['anchor_only']+['']*8)
    print('parts',len(ids),'OBB',len(solid),'anchor_only',len(ids)-len(solid),'isolated OBB',sum(cnt[solid]==0))
    for row in args.row:
        q=p[[ix[int(i)] for i in row.split(',')]]
        if len(q)<2:ap.error('row requires two or more IDs')
        d=q-q.mean(0)
        u=np.array(args.direction) if args.direction else np.linalg.svd(d,full_matrices=False)[2][0]
        if not np.linalg.norm(u):ap.error('zero direction')
        u=u/np.linalg.norm(u)
        w=d@u
        if w[-1]<w[0]:w=-w;u=-u
        print(row,'direction',u,'max_off_line',np.linalg.norm(d-w[:,None]*u,axis=1).max(),'pitch',np.diff(w))
if __name__=='__main__':main()
