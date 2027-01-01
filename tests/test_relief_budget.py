import sys
import unittest
import numpy as np
from test_p0 import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from relief_budget import marginal_scores, exchange


class Budget(unittest.TestCase):
    def test_gain_with_occlusion_and_fixed_parts(self):
        ids = np.array([0, 1, 1, 2, 3])
        ref = np.array([0., 1., 0., 2., np.nan])
        gains = marginal_scores(ids, np.zeros(5), np.ones(5), ref, 3)
        np.testing.assert_allclose(gains, [[0,0,0,0],[2,0,.45,-.45],
                                            [1,0,0,0],[0,0,0,0]])

    def test_exchange(self):
        drop, take = exchange([8, 1, 0, 2], [0, 2, 9, 4, -1], 1, 1.5)
        self.assertEqual(drop.tolist(), [2, 1])
        self.assertEqual(take.tolist(), [2, 3, 1])
        self.assertEqual(len(exchange([1], [1], 0, 1)[1]), 0)
        self.assertEqual(len(exchange([0], [-1], 1)[1]), 0)
        with self.assertRaises(ValueError):
            exchange([1], [np.nan])


    def test_turned_rim(self):
        from ring_profile import sections
        angles = np.arange(24)*np.pi/12
        rim = np.stack([np.cos(angles),np.zeros_like(angles),np.sin(angles)],1)
        tris = []
        for size, height in [(0.078,0.),(.105,.21)]:
            pts = rim*size+[0,height,0]
            for a,b in zip(pts,np.roll(pts,1,axis=0)):
                tris.append([[0,height,0],a,b])
        hits = list(sections(np.array(tris)))
        self.assertEqual(len(hits),1)
        np.testing.assert_allclose(hits[0][2:], [.078,.105], atol=1e-5)
        self.assertFalse(list(sections(np.array(tris[:24]))))

    def test_skip_exit_faces(self):
        from occlusion_fit import next_depth
        batches = iter([(np.array([.2, .4]), np.array([1, 8])),
                        (np.array([.1]), np.array([9]))])
        result = next_depth(lambda o, d: next(batches), np.zeros((2,3)),
                            np.ones((2,3)), np.array([1.,2.]), np.array([1,3]))
        np.testing.assert_allclose(result, [1.3002,2.4001])

    def test_reveal_only_when_supported(self):
        from occlusion_fit import reveal_candidates
        stats = [[100,1,-5,80,5], [100,1,-5,85,65], [2,0,-1,2,0],
                 [80,9,-4,60,5], [0,0,0,0,0]]
        self.assertEqual(reveal_candidates(stats).tolist(),[True,False,False,False,False])

    def test_recess_both_caps(self):
        from relief_transfer import recess_loft
        c, o, b, t = recess_loft(-5., .1, 8., 7., -11.)
        np.testing.assert_allclose([c-o-b,c+o-t,c-o+b,c+o+t],[-11,-11,2.9,2.1])
        with self.assertRaises(ValueError):
            recess_loft(-5.,.1,8.,7.,3.)

    def test_occluded_wall(self):
        from relief_transfer import wall_detail
        f,mask = wall_detail(np.array([.1,.12,.23]),.2,.07,[1,.4,1],.005)
        np.testing.assert_allclose(f,[.2156,.12,.23])
        self.assertEqual(mask.tolist(),[True,False,False])
