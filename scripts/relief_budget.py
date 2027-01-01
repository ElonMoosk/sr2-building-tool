"""Visibility-weighted exchange of decorative panels using registered depths."""
import numpy as np


def marginal_scores(owner, before, after, reference, count, cap=.45):
    """Sum capped absolute depth error saved by each visible panel.
    Owner 0 is fixed geometry. Inputs use one depth convention including sky.
    """
    if cap <= 0 or owner.shape != reference.shape or before.shape != after.shape or before.shape != reference.shape:
        raise ValueError("inconsistent depth maps or cap")
    if owner.size and (owner.min() < 0 or owner.max() > count):
        raise ValueError("owner outside the panel table")
    valid = (owner > 0) & np.isfinite(before) & np.isfinite(after) & np.isfinite(reference)
    gain = np.minimum(abs(before[valid]-reference[valid]), cap)
    gain -= np.minimum(abs(after[valid]-reference[valid]), cap)
    ids = owner[valid]
    return np.column_stack([np.bincount(ids, weights=w, minlength=count+1)
                            for w in (np.ones_like(gain), gain, gain.clip(min=0), gain.clip(max=0))])


def exchange(old, proposals, spare=0, margin=1.25):
    """Only for independently supported ornaments. Prefer existing parts on ties."""
    if spare < 0 or margin < 1 or not np.isfinite(margin):
        raise ValueError("invalid budget or margin")
    old, proposals = np.asarray(old), np.asarray(proposals)
    if not np.isfinite(old).all() or not np.isfinite(proposals).all():
        raise ValueError("non-finite benefit")
    ranked = np.argsort(-proposals, kind="stable")
    ranked = ranked[proposals[ranked] > 0]
    cheap = np.argsort(old, kind="stable")
    n = min(len(cheap), max(0, len(ranked)-spare))
    better = proposals[ranked[spare:spare+n]] > margin*old[cheap[:n]]
    k = int(np.count_nonzero(better))
    return cheap[:k], ranked[:spare+k]

