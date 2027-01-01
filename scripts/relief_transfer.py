"""Transfer small relief where the reference wall sits behind a coarse hull."""
import numpy as np


def wall_detail(target, hull, envelope, normal, step, max_shift=.24):
    """Prefer measured depths. Limit shifted features to continuous flat walls."""
    if step <= 0 or max_shift <= 0:
        raise ValueError("nonpositive sample scale")
    target, hull, envelope, normal = np.broadcast_arrays(target, hull, envelope, normal)
    gap = target-hull
    local = target-envelope
    shifted = ((gap <= step) & (gap >= -max_shift) &
               (local > 1.5*step) & (local < .16) & (normal > .93))
    offset = np.where(shifted, np.minimum(.045, local*.52), gap)
    return hull + offset, shifted



def recess_loft(center, offset, bottom, top, plane):
    """Move the two back edges to one local depth, holding front edges fixed."""
    front0 = center - offset + bottom
    front1 = center + offset + top
    if not np.isfinite([front0, front1, plane]).all() or min(front0, front1) <= plane:
        raise ValueError("invalid wall depth")
    return ((front0 + front1 + 2*plane)/4, (front1-front0)/4,
            (front0-plane)/2, (front1-plane)/2)
