"""Global detail-aware quadric reduction for triangulated decorative shells."""

import numpy as np


def dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def surface(v, f):
    a, b, c = v[f].transpose(1, 0, 2)
    n = np.cross(b - a, c - a)
    length = np.linalg.norm(n, axis=1)
    return n / np.maximum(length[:, None], 1e-30), length


def edges(f):
    e = np.concatenate((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    e.sort(axis=1)
    return np.unique(e, axis=0, return_counts=True)


def priorities(v, e, q, fixed):
    a, b = e.T
    mat = q[a] + q[b]
    mid = (v[a] + v[b]) / 2
    # Regularisation selects a local solution on planar and rank-deficient patches.
    lhs = mat[:, :3, :3] + 1e-9 * np.eye(3)
    optimum = np.linalg.solve(lhs, (1e-9 * mid - mat[:, :3, 3])[..., None])[..., 0]
    cost = np.full(len(a), np.inf)
    target = mid.copy()
    span = dot(v[a] - v[b], v[a] - v[b])
    for p in (v[a], v[b], mid, optimum):
        pos = np.where(fixed[a, None], v[a], np.where(fixed[b, None], v[b], p))
        delta = pos - mid
        h = np.column_stack((pos, np.ones(len(pos))))
        value = np.einsum("ij,ijk,ik->i", h, mat, h)
        accept = (value < cost) & (dot(delta, delta) <= span * 0.36)
        target[accept] = pos[accept]
        cost[accept] = value[accept]
    return np.maximum(cost, 0) + span * 1e-4, target


def simplify(mesh, goal, protect=(), relax=False):
    """Spend one budget across disjoint meshes, protecting sharp and small features."""
    if goal < 1:
        raise ValueError("No surface budget left")
    if not mesh:
        raise ValueError("Missing surface components")
    sizes = np.array([len(f) for _, _, f in mesh])
    if goal >= sizes.sum():
        return mesh
    offsets = np.cumsum([0] + [len(v) for _, v, _ in mesh])
    v = np.vstack([w for _, w, _ in mesh])
    f = np.vstack([t + int(offsets[i]) for i, (_, _, t) in enumerate(mesh)]).astype(
        np.int64
    )
    groups = np.repeat(np.arange(len(mesh)), sizes)
    # Solve in a common local coordinate frame to avoid cancellation far from origin.
    origin = (v.max(axis=0) + v.min(axis=0)) * 0.5
    v = v.astype(float) - origin
    fixed = np.repeat([names[0] in protect for names, _, _ in mesh], np.diff(offsets))
    e, counts = edges(f)
    fixed[e[counts > 2]] = True
    if not relax:
        fixed[e[counts == 1]] = True
    normal, area = surface(v, f)
    plane = np.column_stack((normal, -dot(normal, v[f[:, 0]])))
    # Partial area weighting balances large hull panels against small raised relief.
    weight = np.maximum(area, 1e-18) ** 0.28
    errors = plane[:, :, None] * plane[:, None, :] * weight[:, None, None]
    q = np.zeros((len(v), 4, 4))
    for col in f.T:
        np.add.at(q, col, errors)
    # Add constraints normal to feature edges. A sharp corner costs more
    # than a flat interior vertex even on a thin sheet with very little area.
    lines = np.concatenate((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    lines.sort(axis=1)
    order = np.lexsort((lines[:, 1], lines[:, 0]))
    starts = (np.cumsum(counts) - counts)[counts == 2]
    pairs = order[np.column_stack((starts, starts + 1))] % len(f)
    e = e[counts == 2]
    sharp = dot(normal[pairs[:, 0]], normal[pairs[:, 1]]) < 0.70
    a, b = e[sharp].T
    direction = v[a] - v[b]
    length = np.linalg.norm(direction, axis=1)
    direction /= np.maximum(length[:, None], 1e-30)
    for face in pairs[sharp].T:
        n = np.cross(direction, normal[face])
        line = np.column_stack((n, -dot(n, v[a])))
        qedge = (
            line[:, :, None] * line[:, None, :] * (0.16 * length**0.5)[:, None, None]
        )
        np.add.at(q, a, qedge)
        np.add.at(q, b, qedge)
    # Anchor directional extrema of every component to retain its silhouette.
    directions = np.array(
        [
            [a, b, c]
            for a in (-1, 0, 1)
            for b in (-1, 0, 1)
            for c in (-1, 0, 1)
            if a or b or c
        ],
        dtype=float,
    )
    for i, (_, points, _) in enumerate(mesh):
        extremal = offsets[i] + np.unique((points @ directions.T).argmax(0))
        rows = np.broadcast_to(np.eye(3), (len(extremal), 3, 3))
        anchor = np.concatenate((rows, -v[extremal, :, None]), axis=2)
        q[extremal] += 0.65 * (anchor.transpose(0, 2, 1) @ anchor)
    # Allocate extra fidelity to long silhouette-bearing components.
    extents = np.array([np.ptp(w, axis=0).max() for _, w, _ in mesh])
    gain = 1 + 7 * (extents / extents.max()) ** 2
    q *= np.repeat(gain, np.diff(offsets))[:, None, None]
    remaining = sizes.copy()
    floor = np.minimum(sizes, 6)
    while len(f) > goal:
        normal, _ = surface(v, f)
        e, counts = edges(f)
        active = (remaining > floor)[groups]
        movable = np.zeros(len(v), bool)
        movable[f[active]] = True
        e = e[(counts == 2) & ~fixed[e].all(axis=1) & movable[e[:, 0]]]
        if not len(e):
            break
        cost, points = priorities(v, e, q, fixed)
        incident = [set() for _ in v]
        rows = f.tolist()
        for i, (a, b, c) in enumerate(rows):
            incident[a].add(i)
            incident[b].add(i)
            incident[c].add(i)
        used = set()
        deleted = set()
        parent = np.arange(len(v))
        # A whole independent set also includes costly tips of large panels.
        # Reprice before moving into the next cost band.
        accepted_limit = max(1, len(f) // 18)
        threshold = np.partition(cost, len(cost) // 5)[len(cost) // 5]
        for k in np.argsort(cost, kind="stable"):
            if deleted and (len(deleted) >= accepted_limit or cost[k] > threshold):
                break
            a, b = map(int, e[k])
            if a in used or b in used:
                continue
            common = incident[a] & incident[b]
            g = groups[next(iter(common))]
            if remaining[g] - 2 < floor[g]:
                continue
            # Link condition excludes pinches and duplicate neighboring triangles.
            one = {u for i in incident[a] for u in rows[i]}
            two = {u for i in incident[b] for u in rows[i]}
            if len(one & two) != 4 or len(one | two) <= 4:
                continue
            near = sorted((incident[a] | incident[b]) - common)
            if not near:
                continue
            # A tetrahedral pocket can have shared opposite edges even when
            # the common vertex count passes. Reject duplicate output faces.
            keys = {tuple(sorted(a if u == b else u for u in rows[i])) for i in near}
            if len(keys) != len(near):
                continue
            tri = f[near]
            coords = v[tri]
            coords[(tri == a) | (tri == b)] = points[k]
            p, r, s = coords.transpose(1, 0, 2)
            n = np.cross(r - p, s - p)
            if np.any(dot(n, normal[near]) <= 0.25 * np.linalg.norm(n, axis=1)):
                continue
            # No two operations in a batch modify the same triangle.
            used.update(one | two)
            if fixed[b]:
                a, b = b, a
            v[a] = points[k]
            q[a] += q[b]
            parent[b] = a
            deleted.update(common)
            remaining[g] -= 2
            if len(f) - len(deleted) <= goal:
                break
        if not deleted:
            break
        mask = np.ones(len(f), bool)
        mask[list(deleted)] = False
        f = parent[f[mask]]
        groups = groups[mask]
    out = []
    restored = v + origin
    # Keep locked vertices bit-for-bit, including shared seams.
    restored[fixed] = np.vstack([w for _, w, _ in mesh])[fixed]
    for i, (names, _, _) in enumerate(mesh):
        ids, index = np.unique(f[groups == i], return_inverse=True)
        out.append((names, restored[ids], index.reshape(-1, 3).astype(np.int32)))
    return out
