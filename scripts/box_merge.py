"""Pack matching rectangular rails along one local axis without bridging seams."""
from collections import defaultdict
import numpy as np


def packed_intervals(records, tolerance=1e-5):
    """Input (id, compatibility key, local centre, half lengths).
    Return disjoint clusters including their centre, half lengths and axis.
    The longest runs win if a block can be merged on multiple axes.
    """
    if tolerance <= 0:
        raise ValueError("positive tolerance required")
    runs = []
    for axis in range(3):
        rows = defaultdict(list)
        for pid, key, c, h in records:
            if np.min(h) <= tolerance:
                continue
            profile = tuple(round(float(v)/tolerance) for i in range(3)
                            if i != axis for v in (c[i], h[i]))
            rows[key, profile].append((c[axis]-h[axis], c[axis]+h[axis], pid, c, h))
        for row in rows.values():
            ids = []
            for lo, hi, pid, c, h in sorted(row, key=lambda q: q[:3]):
                if ids and lo > end + tolerance:
                    ids = []
                if not ids:
                    start, end = lo, hi
                    center, size = c.copy(), h.copy()
                    ids = [pid]
                    runs.append((ids, center, size, axis))
                else:
                    ids.append(pid)
                    end = max(end, hi)
                    center[axis] = (start+end)/2
                    size[axis] = (end-start)/2
    used = set()
    for group in sorted(runs, key=lambda x: -len(x[0])):
        ids = group[0]
        if len(ids)>1 and used.isdisjoint(ids):
            used.update(ids)
            yield group


def inside_loft(points, offset, bottom, top, tolerance=1e-6):
    """Check candidate bounding corners in an unclamped solid loft's local frame.
    Linear half widths give a convex intersection of six half spaces.
    Use negative tolerance for dissimilar surface materials.
    """
    off = np.asarray(offset, dtype=float)
    if off[1] <= 0 or np.min([bottom, top]) < 0:
        raise ValueError("invalid host dimensions")
    p = np.asarray(points, dtype=float)
    t = p[..., 1, None] / off[1]
    size = bottom + (np.asarray(top)-bottom)*((t+1)/2)
    lateral = abs(p[..., ::2]-t*off[::2]) <= size+tolerance
    vertical = abs(p[..., 1]) <= off[1]+tolerance
    return lateral.all(axis=(-1, -2)) & vertical.all(axis=-1)
