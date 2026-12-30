"""Small synthetic XML only. No installed game or user saves required."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import edit_craft as edit
from craftlib import sha256_of

XML = """<Craft xmlVersion="1" activeCommandPod="1"><Assembly><Parts>
<Part id="1" partType="Pod" position="0,0,0" rotation="0,0,0"><Config/><CommandPod/><Program><Code>abc</Code></Program></Part>
<Part id="2" partType="Test" position="1,0,0" rotation="0,0,0"><Config partScale="1,1,1" materials="2"/><Fuselage topScale="1,1" bottomScale="1,1" offset="0,1,0"/></Part>
<Part id="3" partType="Joint" position="2,0,0" rotation="0,0,0"><Config/><JointRotator limit="90"/><InputController input="Roll"/></Part>
</Parts><Connections>
<Connection partA="1" partB="2" attachPointsA="0" attachPointsB="0"/>
<Connection partA="2" partB="3" attachPointsA="0" attachPointsB="0"/>
</Connections><Bodies><Body id="1" partIds="1,2,3"/></Bodies></Assembly></Craft>"""


class TestP0(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.file = self.dir / "game" / "测试.xml"
        self.file.parent.mkdir()
        self.file.write_text(XML, encoding="utf8")
        self.old = self.file.read_bytes()
        self.script = self.dir / "mod.py"
        self.backups = self.dir / "backups"

    def apply(self, code, dry=True, expected=None):
        self.script.write_text("def main(craft, helpers):\n    " + code, encoding="utf8")
        with contextlib.redirect_stdout(io.StringIO()):
            return edit.cmd_apply(self.file, self.script, self.backups, dry,
                                  expected or sha256_of(self.file))

    def test_nonfinite_rejected(self):
        for dry in [True, False]:
            with self.subTest(dry=dry):
                with self.assertRaises(ValueError):
                    self.apply('craft.parts[2].set("position", "NaN,0,0")', dry)
                self.assertEqual(self.file.read_bytes(), self.old)

    def test_invalid_edits(self):
        for expr in [
            'craft.parts[2].set("rotation","1,2")',
            'craft.parts[2].find("Fuselage").set("offset","0,inf,0")',
            'craft.parts[2].find("Config").set("partScale","0,NaN,1")',
            'craft.parts[2].find("Fuselage").set("topScale","-1,0")',
            'craft.parts[2].find("Fuselage").set("bottomScale","inf,1")',
            'craft.parts[2].set("id","1")',
            'craft.connections[0].set("partB","99")',
            'craft.connections[0].set("partB","1")',
            'craft.root.find("Assembly/Connections").remove(craft.connections[0])',
            'craft.bodies[0].set("partIds","1,2,2")',
            'craft.root.set("activeCommandPod","3")',
        ]:
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                self.apply(expr)
        self.assertEqual(self.old, self.file.read_bytes())

    def test_valid_cone_preview(self):
        self.assertEqual(self.apply('craft.parts[2].find("Fuselage").set("topScale","0,0")'), 0)
        self.assertEqual(self.old, self.file.read_bytes())
        self.assertFalse(self.backups.exists())

    def test_write_backup(self):
        self.assertEqual(self.apply('craft.parts[2].set("position","4,5,6")', False), 0)
        self.assertEqual(next(self.backups.glob("*.xml")).read_bytes(), self.old)
        self.assertEqual(edit.Craft.load(self.file).parts[2].get("position"), "4,5,6")

    def test_stale(self):
        with self.assertRaisesRegex(ValueError, "baseline changed"):
            self.apply("pass", False, "0"*64)
        self.assertEqual(self.old, self.file.read_bytes())

    def test_concurrent(self):
        with self.assertRaisesRegex(ValueError, "save changed"):
            self.apply('craft.path.write_bytes(b"other edit")', False)
        self.assertEqual(self.file.read_bytes(), b"other edit")

    def diff(self, xml):
        other = self.dir / "alt.xml"
        other.write_text(xml, encoding="utf8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            edit.cmd_diff(self.file, other, as_json=True)
        return json.loads(out.getvalue())

    def test_semantics(self):
        for token in ['topScale', 'position', 'materials', 'limit', 'input', 'abc',
                      'activeCommandPod', 'partIds', 'attachPointsA']:
            with self.subTest(token=token):
                changes = self.diff(XML.replace(token, token+"X"))["changes"]
                self.assertIn(token, str(changes))

    def test_rewire(self):
        result = self.diff(XML.replace('partA="2"', 'partA="1"'))
        self.assertIn("partA", str(result["changes"]))

    def test_formatting(self):
        self.assertFalse(self.diff(XML.replace('\n', '  ').replace(
            'id="1" partType="Pod"', 'partType="Pod" id="1"'))["changes"])

    def cli(self, *args):
        return subprocess.run([sys.executable, "-X", "utf8", str(ROOT/"sr2.py"), *args],
                              cwd=self.dir, capture_output=True, encoding="utf8")

    def test_cli(self):
        for cmd in ['info','audit']:
            r = self.cli(cmd, self.file)
            self.assertEqual(r.returncode, 0, r.stderr+r.stdout)
        self.assertEqual(self.cli("doctor").returncode, 0)
        self.assertIn("2.0.0", self.cli("--version").stdout)
        self.assertEqual(self.cli("invalid").returncode, 2)

    def test_render(self):
        out = self.dir/"view.png"
        r = self.cli("render", self.file, "-o", out, "--size", "300,200")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(out.read_bytes().startswith(b"\x89PNG"))


    def test_multiset(self):
        a, b = XML.splitlines()[5:7]
        self.assertFalse(self.diff(XML.replace(a+"\n"+b, b+"\n"+a))["changes"])
        self.assertTrue(self.diff(XML.replace(a,a+a))["changes"])

    def test_part_ids(self):
        a,b = XML.splitlines()[1:3]
        self.assertFalse(self.diff(XML.replace(a+"\n"+b,b+"\n"+a))["changes"])
        self.assertIn("Part[id=2]",str(self.diff(XML.replace('materials="2"','materials="3"'))))
        self.assertIn("Part[id=4]",str(self.diff(XML.replace('id="2"','id="4"'))))

    def test_mirror(self):
        with self.assertRaises(ValueError):
            self.apply('craft.root.append(helpers.ET.fromstring(\'<Symmetry><Group mode="Mirror" rootPartId="1"><Slice parts="2"/><Slice parts="99"/></Group></Symmetry>\'))')

    def test_attachment(self):
        with self.assertRaises(ValueError):
            self.apply('craft.parts[2].set("partType","Fuselage1"); craft.connections[0].set("attachPointsB","77")')

    def test_geometry(self):
        self.file.write_text(XML.replace('partType="Test"', 'partType="Fuselage1"'),encoding="utf8")
        out = self.dir/"test.csv"
        r = self.cli("geometry",self.file,"-o",out,"--tol","0.001")
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn("Fuselage1,OBB",out.read_text(encoding="utf-8-sig"))

    def test_apply_cli(self):
        self.script.write_text('def main(craft, helpers): craft.parts[2].set("position","2,3,4")')
        r = self.cli("apply",self.file,"--script",self.script,"--backup-dir",self.backups,
                     "--expect-sha256",sha256_of(self.file))
        self.assertEqual(r.returncode,0,r.stderr)
        diff = self.cli("diff",next(self.backups.glob("*.xml")),self.file,"--json")
        self.assertEqual(len(json.loads(diff.stdout)["changes"]),1)
