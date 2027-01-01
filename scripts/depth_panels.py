"""Greedy rectangular decomposition of missing relief in registered depth maps."""
import numpy as np


def patches(front, base, facing, valid, step, minimum=.01, maximum=.85, planes=None):
    """Depth increases toward the camera. Emit half-open pixel boxes and depth range.
    Continue a panel only across smooth front surfaces and supported pixels.
    """
    if step <= 0 or not 0 < minimum < maximum:
        raise ValueError("invalid depth limits")
    gap = front - base
    mask = (valid & np.isfinite(gap) & (gap >= minimum) & (gap <= maximum)
            & (facing >= .73))
    limit = step * .91
    across = (abs(np.diff(front, axis=1)) < limit) & (abs(np.diff(base, axis=1)) < .12)
    if planes is not None:
        across &= np.diff(planes, axis=1) == 0
    prev = {}
    for y, row in enumerate(mask):
        joined = row[1:] & row[:-1] & across[y]
        starts = np.flatnonzero(row & ~np.r_[False, joined])
        ends = np.flatnonzero(row & ~np.r_[joined, False])+1
        active = {}
        for x, right in zip(starts, ends):
            while x < right:
                stop = min(right, x+100)
                while stop-x>1 and np.ptp(front[y,x:stop]) > step*1.9:
                    stop = x + (stop-x)//2
                low = front[y,x:stop].min()
                high = front[y,x:stop].max()
                back = base[y,x:stop].min()
                key = x, stop
                top = y
                if key in prev and (planes is None or planes[y-1,x]==planes[y,x]):
                    t, lo, hi, b = prev[key]
                    if (max(high,hi)-min(low,lo) <= step*1.9 and
                            abs(back-b)<.1 and y-t<100):
                        prev.pop(key)
                        top, low, high, back = t, min(low,lo), max(high,hi), min(back,b)
                active[key] = top, low, high, back
                x = stop
        for (x, end), (t, lo, hi, b) in prev.items():
            yield x, end, t, y, (lo+hi)*.5, b
        prev = active
    for (x, end), (t, lo, hi, b) in prev.items():
        yield x, end, t, len(mask), (lo+hi)*.5, b
