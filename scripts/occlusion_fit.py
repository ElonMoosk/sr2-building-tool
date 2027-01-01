"""Multi-view fitting helpers for independently attached, non-functional trim."""
import numpy as np


def reveal_candidates(scores, minimum=8, margin=1.45):
    """Use actual next-hit error, not distance to the original bare hull.
    Columns: hits, gain, negative loss, overhang hits, matched hits.
    The caller must exclude functional parts, supports and locked geometry.
    """
    a = np.asarray(scores, dtype=float)
    if a.ndim != 2 or a.shape[1] != 5 or not np.isfinite(a).all():
        raise ValueError("expected five finite columns")
    hits, gain, loss, over, match = a.T
    if minimum <= 0 or margin < 1 or np.any(gain < 0) or np.any(loss > 0):
        raise ValueError("invalid evidence or threshold")
    return ((hits >= minimum) & (over > hits*.27) &
            (match < hits*.6) & (-loss > margin*gain+.04))


def next_depth(cast, origins, directions, first_depth, first_id, epsilon=.0001, limit=5):
    """Skip exit faces of the current owner. Unresolved rays receive no credit."""
    depth = first_depth.copy()
    active = np.arange(len(depth))
    for _ in range(limit):
        if not len(active):
            break
        ray = directions[active]
        advance, owner = cast(origins[active]+(depth[active,None]+epsilon)*ray, ray)
        depth[active] += advance+epsilon
        active = active[owner == first_id[active]]
    depth[active] = first_depth[active]
    return depth

