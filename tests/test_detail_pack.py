import sys
import unittest

import numpy as np
from test_p0 import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from box_merge import packed_intervals, inside_loft
from depth_panels import patches


class DetailPack(unittest.TestCase):
    def test_pack(self):
        records = [(i, key, np.array([x, 0., 0.]), np.ones(3)) for i, (key, x)
                   in enumerate([("a", 0.), ("a", 1.), ("a", 3.),
                                 ("a", 5.01), ("b", -2.)])]
        (ids, center, size, axis), = packed_intervals(records)
        self.assertEqual(ids, [0, 1, 2])
        self.assertEqual(axis, 0)
        np.testing.assert_allclose(center, [1.5, 0, 0])
        np.testing.assert_allclose(size, [2.5, 1, 1])

    def test_taper_and_shift(self):
        pts = np.array([[[1.2,1,0], [-1.9,-1,0]], [[1.6,1,0], [0,0,0]]])
        result = inside_loft(pts, [.5,1,0], [2,1], [1,1])
        self.assertEqual(result.tolist(), [True, False])

    def test_panel_boundaries(self):
        z = np.ones((4, 8))
        plane = np.zeros_like(z)
        plane[:, 4:] = 1
        valid = z > 0
        valid[1, 1] = False
        count = np.zeros_like(z)
        for x, h, y, e, front, back in patches(z, z-.1, z, valid, .02, planes=plane):
            self.assertEqual(np.ptp(plane[y:e, x:h]), 0)
            count[y:e, x:h] += 1
        np.testing.assert_array_equal(count, valid)

