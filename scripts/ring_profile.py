"""Recover coaxial turned details from mesh sections with planar rims."""
import numpy as np


def sections(triangles, tolerance=.00045):
    normals = np.cross(triangles[:,1]-triangles[:,0], triangles[:,2]-triangles[:,0])
    lengths = np.linalg.norm(normals, axis=1)
    normals = normals[lengths > 1e-10]/lengths[lengths > 1e-10, None]
    if len(normals)<12:
        return
    normals *= np.where(normals[np.arange(len(normals)), abs(normals).argmax(1)]<0,-1,1)[:,None]
    _, groups, counts = np.unique(normals.round(2), axis=0, return_inverse=True, return_counts=True)
    pts = np.unique(triangles.reshape(-1,3).round(6), axis=0)
    for i in np.argsort(-counts)[:3]:
        if counts[i]<8:
            break
        axis = normals[groups.ravel()==i].mean(0)
        axis /= np.linalg.norm(axis)
        h = pts @ axis
        order = h.argsort()
        hits = []
        for ring in np.split(order, np.flatnonzero(np.diff(h[order])>tolerance)+1):
            if len(ring)<8:
                continue
            p = pts[ring]
            # Sample circumcentres for clipped arcs and nested flange rings.
            rng = np.random.default_rng(len(p))
            a,b,c = p[rng.integers(len(p), size=(3,128))]
            u,v = b-a,c-a
            normal = np.cross(u,v)
            sq = lambda x: (x*x).sum(1)[:,None]
            centers = a+(sq(u)*np.cross(v,normal)+sq(v)*np.cross(normal,u))/(2*np.maximum(sq(normal),1e-18))
            radii = np.linalg.norm(centers-a, axis=1)
            residual = abs(np.linalg.norm(centers[:,None]-p, axis=2)-radii[:,None])
            votes = (residual<np.maximum(tolerance,radii[:,None]*.008)).sum(1)
            votes[(radii<.005)|(radii>.6)|(sq(normal).ravel()<1e-15)] = 0
            best = (votes + .2*radii.clip(0,.6)).argmax()
            if votes[best]<max(8,len(p)*.3):
                continue
            center,radius = centers[best],radii[best]
            rim = p[residual[best]<max(tolerance,radius*.008)]-center
            if np.linalg.eigvalsh(rim.T@rim)[1]<.14*len(rim)*radius**2:
                continue
            # Refine against the entire arc in its local plane.
            _, _, axes = np.linalg.svd(rim, full_matrices=False)
            xy = rim @ axes[:2].T
            fit = np.linalg.lstsq(np.column_stack([xy*2,np.ones(len(xy))]),
                                  np.sum(xy**2,axis=1),rcond=None)[0]
            center = center + fit[:2] @ axes[:2]
            radius = np.sqrt(max(0, fit[2]+fit[:2]@fit[:2]))
            if not .005<=radius<=.6:
                continue
            hits.append((center,radius))
        if len(hits)<2:
            continue
        for (p,r),(q,s) in zip(hits,hits[1:]):
            if np.linalg.norm(np.cross(q-p,axis))>.23*min(r,s):
                continue
            if .003<np.linalg.norm(q-p)<min(2,15*max(r,s)):
                yield p,q,r,s
        break
