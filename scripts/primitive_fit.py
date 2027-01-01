"""Fit a closed, consistently wound rectangular loft to one SR2 part."""
import numpy as np


def rectangular_loft(triangles):
    """Return section centres, frame and widths/depths. Reject cutouts and twists."""
    triangles = np.asarray(triangles, dtype=float)
    if len(triangles) != 12:
        return None
    pts, ids = np.unique(triangles.reshape(-1, 3), axis=0, return_inverse=True)
    if len(pts) != 8:
        return None
    ids = ids.reshape(-1, 3)
    edges = (ids * 8 + np.roll(ids, -1, 1)).flatten()
    if len(set(edges)) != 36 or set(edges) != set(edges % 8 * 8 + edges // 8):
        return None
    origin = pts.mean(0)
    pts = pts - origin
    eps = np.ptp(pts, axis=0).max() * 1e-6
    # A rectangular cap has a right angle, even when the opposite cap is offset.
    for tri in ids:
        a, b, c = pts[tri]
        y = np.cross(b-a, c-a)
        norm = np.linalg.norm(y)
        if norm <= eps**2:
            continue
        y /= norm
        heights = pts @ y
        if np.ptp(heights) <= eps * 4:
            continue
        low = abs(heights - heights.min()) <= eps
        high = abs(heights - heights.max()) <= eps
        if low.sum() != 4 or high.sum() != 4:
            continue
        x = min((b-a, c-a, c-b), key=np.linalg.norm)
        x = x / np.linalg.norm(x)
        frame = np.column_stack((x, y, np.cross(x, y)))
        loc = pts @ frame
        caps = []
        signs = np.zeros((8, 3), dtype=int)
        for mask in (low, high):
            cap = loc[mask]
            mid = cap.mean(0)
            size = np.ptp(cap[:, ::2], axis=0)
            if min(size) <= 4*eps or np.max(abs(abs(cap[:, ::2]-mid[::2])-size/2)) > eps:
                break
            signs[mask] = np.sign(cap - mid)
            caps.append((origin + mid @ frame.T, size))
        if len(caps) != 2:
            continue
        signs[:, 1] = np.where(low, -1, 1)
        if len(set(map(tuple, signs))) != 8:
            continue
        # Each source face must lie on one of the six corresponding sides.
        sides = np.ptp(signs[ids], axis=1) == 0
        if np.all(sides.sum(1) == 1) and np.all(sides.sum(0) == 4):
            return caps[0][0], caps[1][0], frame, caps[0][1], caps[1][1]
    return None

def mount_plan(size, direction, gap, extend, overlap=0.004):
    """For a ray to the host, extend only the hidden face of a short box.
    Returns centre shift along ray, new dimensions, needs separate support.
    """
    if gap <= 0:
        return 0., size, False
    axis = direction % 3
    if not extend or gap > max(2 * size[axis], 0.085):
        return 0., size, True
    result = np.array(size, dtype=float)
    result[axis] += gap + overlap
    return (gap + overlap) / 2, result, False


def detail_score(missing, visible, occupancy, priority=1.0):
    """Reward missing area across registered depth views. Ignore hidden groups."""
    if visible <= 0 or missing <= 0:
        return 0.0
    return (missing + .001)**.56 * (missing / visible)**.48 * occupancy**1.5 * priority


def oriented_detail(a, minimum, maximum, large):
    """Approximation for decorative solids only. Never use for open or functional geometry.
    Returns centre, rotation, dimensions and signed-volume fill fraction (absolute).
    Length thresholds are expressed in the same units as the input vertices.
    """
    a = np.asarray(a, dtype=float)
    if not len(a) or not np.isfinite(a).all():
        return None
    pts=np.unique(a.reshape(-1,3),axis=0)
    # Project into local frame of large faces, retain the tightest enclosing box.
    u=a[:,1]-a[:,0];v=a[:,2]-a[:,0];n=np.cross(u,v)
    area=np.linalg.norm(n,axis=1)
    if not area.max()>0:return
    sel=np.argsort(-area)[:4];sel=sel[area[sel]>0]
    y=n[sel]/area[sel,None]
    x=np.vstack((u[sel],v[sel],v[sel]-u[sel]))
    x/=np.linalg.norm(x,axis=1)[:,None]
    y=np.tile(y,(3,1))
    basis=np.stack((x,y,np.cross(x,y)),axis=-1)
    loc=pts@basis
    lo,hi=loc.min(1),loc.max(1);dims=hi-lo
    k=np.argmin(dims.prod(1))
    A=basis[k];d=dims[k];c=A@((hi[k]+lo[k])/2)
    if min(d)<=0 or min(d)<minimum or max(d)>maximum:return
    vol=np.abs(np.einsum("ij,ij->i",n,a[:,0]-c).sum())/6
    occ=vol/np.prod(d)
    if occ<.29 or occ>1.1:return
    if occ<.56 and d.max()>large:return
    return c,A,d,occ
