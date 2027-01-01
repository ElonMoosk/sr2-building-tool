import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from test_p0 import ROOT, XML

sys.path.insert(0, str(ROOT / "scripts"))
import mesh_craft as mesh
from craftlib import Craft, fuselage_vertices, rotation_matrix

SQUARE = """o Plate
v 0 0 0
v 1 0 0
v 1 1 0
v 0 1 0
f 1/1 2/2 3/3
f -4 -2 -1
"""


class MeshTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.d = Path(folder.name)
        self.obj = self.d / "source.obj"
        self.obj.write_text(SQUARE, encoding="utf8")
        self.base = self.d / "base.xml"
        self.base.write_text(XML, encoding="utf8")

    def run_mesh(self, *args):
        out = io.StringIO()
        with (
            patch.object(sys, "argv", ["mesh", str(self.obj), *map(str, args)]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            mesh.main()
        return json.loads(out.getvalue().splitlines()[-1])

    def test_skew_loft(self):
        points = np.array([[0,0,0],[3,0,0],[3,0,2],[0,0,2],
                           [2,3,1],[4,3,1],[4,3,2],[2,3,2]])
        world = points @ np.array(rotation_matrix([18,62,15])).T
        self.obj.write_text("o Rail\n" + "".join("v %s %s %s\n" % tuple(v) for v in world)
                            + "f 1 2 3\nf 1 3 4\nf 8 7 6\nf 8 6 5\nf 1 5 6\nf 1 6 2\nf 2 6 7\nf 2 7 3\nf 3 7 8\nf 3 8 4\nf 4 8 5\nf 4 5 1\n")
        out = self.d / "loft.xml"
        args = ["--template", self.base, "--primitives", "--max-parts", 4, "-o", out]
        with self.assertRaises(SystemExit):
            self.run_mesh(*args, "--protect", "Rail")
        row = self.run_mesh(*args, "--translate", 1, 2, 3)
        self.assertEqual(row["lofts"], 1)
        actual = np.array(fuselage_vertices(Craft.load(out).parts[4]))
        for v in world:
            self.assertLess(np.linalg.norm(actual-v-[1,2,3], axis=1).min(), 1e-5)

    def test_detail_fit(self):
        from primitive_fit import detail_score, oriented_detail, rectangular_loft
        v = np.array([[0,0,0],[3,0,0],[3,0,2],[0,0,2],
                      [0,1,0],[3,1,0],[3,1,2],[0,1,2]])
        tris = v[[[0,1,2],[0,2,3],[7,6,5],[7,5,4],[0,4,5],[0,5,1],
                  [1,5,6],[1,6,2],[2,6,7],[2,7,3],[3,7,4],[3,4,0]]]
        self.assertIsNone(rectangular_loft(tris[:-1]))
        self.assertIsNotNone(rectangular_loft(tris))
        c, _, d, occ = oriented_detail(tris, .001, 4, .6)
        np.testing.assert_allclose(c, [1.5,.5,1])
        np.testing.assert_allclose(sorted(d), [1,2,3])
        self.assertAlmostEqual(occ, 1.)
        self.assertEqual(detail_score(0, 0, 1), 0.)
        self.assertGreater(detail_score(8, 10, 1), detail_score(2, 10, 1))

    def test_mount(self):
        from primitive_fit import mount_plan
        shift, dims, support = mount_plan([1, .2, 2], 4, .1, True)
        self.assertFalse(support)
        self.assertAlmostEqual(dims[1]/2 - shift, .1)
        self.assertTrue(mount_plan([1, .2, 2], 4, .7, True)[2])

    def test_merge(self):
        out = self.d / "out.xml"
        row = self.run_mesh("-o", out, "--template", self.base)
        self.assertEqual(row["merged"], 1)
        craft = Craft.load(out)
        self.assertEqual(len(craft.parts), 4)
        self.assertEqual(self.base.read_text(encoding="utf8"), XML)
        self.assertEqual(craft.body_of()[4], "1")
        with self.assertRaises(SystemExit):
            self.run_mesh("-o", out, "--template", self.base)

    def test_bent_or_split(self):
        for obj in (
            SQUARE.replace("v 0 1 0", "v 0 1 0.1"),
            SQUARE.replace("f -4", "usemtl gold\nf -4"),
        ):
            self.obj.write_text(obj)
            v, batches = mesh.load_obj(self.obj)
            self.assertEqual(
                sum(
                    len(list(mesh.panels(w, f)))
                    for _, w, f in mesh.reduce_mesh(v, batches, None)
                ),
                2,
            )

    def test_geometry_roundtrip(self):
        for rotation in [[23, 47, 12], [90, 30, 0], [-90, 30, 0], [0, 0, 0]]:
            for top in [0, 1.3]:
                vertices = np.array([[0, 0, 0], [2, 0, 0], [1, 3, 0], [1 + top, 3, 0]])
                world = vertices @ np.array(rotation_matrix(rotation)).T + [3, 2, 1]
                panel = mesh.panel_part(4, world, 0.01, "1", "0")
                rings = np.array(fuselage_vertices(panel)).reshape(2, 2, 2, 3)
                np.testing.assert_allclose(
                    rings.mean(axis=2).reshape(4, 3), world, atol=1e-8
                )

    def test_bad_mesh(self):
        for face in ["f 1 2 3 4", "f 0 2 3", "f 1 1 1", "f 1 2 10"]:
            self.obj.write_text(SQUARE.split("f ")[0] + face)
            with self.assertRaises(SystemExit):
                self.run_mesh("-o", self.d / "out.obj")
        self.assertFalse((self.d / "out.obj").exists())

    def test_budget(self):
        try:
            import fast_simplification  # noqa: F401
        except ImportError:
            self.skipTest("Optional QEM dependency not installed")
        obj = """o Oct
v 1 0 0
v 0 1 0
v -1 0 0
v 0 -1 0
v 0 0 1
v 0 0 -1
f 1 2 5
f 2 3 5
f 3 4 5
f 4 1 5
f 2 1 6
f 3 2 6
f 4 3 6
f 1 4 6
"""
        self.obj.write_text(obj)
        r = self.run_mesh("-o", self.d / "a.obj", "--target", "4")
        self.assertEqual(r["panels"], 4)
        r = self.run_mesh("-o", self.d / "b.obj", "--target", "4", "--protect", "Oct")
        self.assertEqual(r["panels"], 8)
        self.assertFalse(r["target_met"])

    def test_total_cap(self):
        out = self.d / "budget.xml"
        result = self.run_mesh(
            "-o",
            out,
            "--template",
            self.base,
            "--max-parts",
            "4",
            "--translate",
            "2",
            "3",
            "4",
        )
        self.assertEqual(result["total"], 4)
        self.assertEqual(Craft.load(out).parts[4].get("position"), "2.5,3.5,4")
        for budget in ("3", "2", "-2"):
            path = self.d / "fail.xml"
            with self.assertRaises(SystemExit):
                self.run_mesh(
                    "-o", path, "--template", self.base, "--max-parts", budget
                )
            self.assertFalse(path.exists())

    def test_protected_component(self):
        path = self.d / "locked.obj"
        with self.assertRaises(SystemExit):
            self.run_mesh("-o", path, "--max-parts", 1, "--protect", "Plate")
        self.assertFalse(path.exists())

    def test_global_reduction(self):
        from panel_budget import simplify

        n = 10
        points = np.array([(x, y, 0.0) for y in range(n) for x in range(n)])
        faces = np.array(
            [
                [j, j + 1, j + n] if side == 0 else [j + 1, j + n + 1, j + n]
                for j in range(n * (n - 1))
                if j % n < n - 1
                for side in (0, 1)
            ]
        )
        data = [
            ((name, "", ""), points.copy(), faces.copy()) for name in ("lock", "deck")
        ]
        original = points.copy()
        limit = len(faces) + 82
        result = simplify(data, limit, ["lock"])
        self.assertLessEqual(sum(len(f) for _, _, f in result), limit)
        np.testing.assert_array_equal(result[0][1], original)
        np.testing.assert_array_equal(data[1][1], original)
        _, v, f = result[1]
        border = points[((points[:, :2] == 0) | (points[:, :2] == n - 1)).any(axis=1)]
        self.assertTrue(set(map(tuple, border)) <= set(map(tuple, v)))
        a, b, c = v[f].transpose(1, 0, 2)
        self.assertTrue((np.cross(b - a, c - a)[:, 2] > 0).all())
        self.assertEqual(len({tuple(sorted(t)) for t in f}), len(f))

    def test_core_and_light_unchanged(self):
        import xml.etree.ElementTree as ET

        base = XML.replace(
            "<CommandPod/>",
            '<CommandPod/><FlightProgram><Program name="heavy"/></FlightProgram>',
        )
        base = base.replace(
            "<Config/><JointRotator", '<Config/><LightPart range="50"/><JointRotator'
        )
        self.base.write_text(base, encoding="utf8")
        out = self.d / "safe.xml"
        self.run_mesh("-o", out, "--template", self.base, "--max-parts", 4)
        original, result = Craft.load(self.base), Craft.load(out)
        for i, p in original.parts.items():

            def key(node):
                return ET.canonicalize(
                    ET.tostring(node, encoding="unicode"), strip_text=True
                )

            self.assertEqual(key(p), key(result.parts[i]))
        self.assertEqual(result.root.get("activeCommandPod"), "1")

    def test_no_overwrite_on_budget_failure(self):
        target = self.d / "existing.xml"
        target.write_bytes(b"unchanged")
        with self.assertRaises(SystemExit):
            self.run_mesh("-o", target, "--template", self.base, "--max-parts", "1")
        self.assertEqual(target.read_bytes(), b"unchanged")

    def test_unattainable_obj_limit(self):
        target = self.d / "small.obj"
        with self.assertRaises(SystemExit):
            self.run_mesh("-o", target, "--max-parts", 1)
        self.assertFalse(target.exists())

    def test_material_and_mode_guards(self):
        target = self.d / "out.xml"
        for args in (
            ["--target", 4, "--max-parts", 6],
            ["--material", "99"],
            ["--max-parts", 0],
            ["--translate", "0", "NaN", "1"],
        ):
            with self.assertRaises(SystemExit):
                self.run_mesh("-o", target, "--template", self.base, *args)
        self.assertFalse(target.exists())
