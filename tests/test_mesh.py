import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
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
        with patch.object(sys, "argv", ["mesh", str(self.obj), *map(str,args)]), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            mesh.main()
        return json.loads(out.getvalue().splitlines()[-1])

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
        for obj in (SQUARE.replace("v 0 1 0","v 0 1 0.1"),
                    SQUARE.replace("f -4","usemtl gold\nf -4")):
            self.obj.write_text(obj)
            v,batches = mesh.load_obj(self.obj)
            self.assertEqual(sum(len(list(mesh.panels(w,f))) for _,w,f in
                                 mesh.reduce_mesh(v,batches,None)),2)

    def test_geometry_roundtrip(self):
        for rotation in [[23,47,12], [90,30,0], [-90,30,0], [0,0,0]]:
            for top in [0, 1.3]:
                vertices = np.array([[0,0,0],[2,0,0],[1,3,0],[1+top,3,0]])
                world = vertices @ np.array(rotation_matrix(rotation)).T + [3,2,1]
                panel = mesh.panel_part(4,world,.01,"1","0")
                rings = np.array(fuselage_vertices(panel)).reshape(2,2,2,3)
                np.testing.assert_allclose(rings.mean(axis=2).reshape(4,3),world,atol=1e-8)

    def test_bad_mesh(self):
        for face in ["f 1 2 3 4","f 0 2 3","f 1 1 1","f 1 2 10"]:
            self.obj.write_text(SQUARE.split("f ")[0]+face)
            with self.assertRaises(SystemExit):
                self.run_mesh("-o", self.d/"out.obj")
        self.assertFalse((self.d/"out.obj").exists())

    def test_budget(self):
        try:
            import fast_simplification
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
        r = self.run_mesh("-o",self.d/"a.obj","--target","4")
        self.assertEqual(r["panels"],4)
        r = self.run_mesh("-o",self.d/"b.obj","--target","4","--protect","Oct")
        self.assertEqual(r["panels"],8)
        self.assertFalse(r["target_met"])
