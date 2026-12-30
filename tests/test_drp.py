import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape
from organizador import drp
from organizador.service import analyze, organize, repair_drp


class PoolTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.media = self.root / "Toma & día.mp4"
        self.media.write_bytes(b"fixture")
        self.project = self.root / "corte.drp"

    def make(self, media, flag=129):
        parts = [(10, b"", b""), (18, b"clip", b""), (50,b"clip",b""), (104,b"\x04",b"h\x04")]
        token = drp.encode_clip(parts, flag, str(media))
        with zipfile.ZipFile(self.project, "w") as z:
            z.writestr("MediaPool/Master/MpFolder.xml", b"<Pool><Clip>"+token+b"</Clip></Pool>")
            z.writestr("SeqContainer/A.xml", f"<MediaFilePath>{escape(str(media))}</MediaFilePath>")
            z.writestr("unchanged.bin", bytes(range(256)))

    def test_pool_and_timeline(self):
        self.make(self.media)
        before = self.project.read_bytes()
        result = organize(self.project, self.root/"Nuevos & edición", apply=True)
        dst = result["proyecto_destino"]
        self.assertEqual(before, self.project.read_bytes())
        with zipfile.ZipFile(dst) as z:
            path = ElementTree.fromstring(z.read("SeqContainer/A.xml")).text
            self.assertEqual(drp.pool_paths(dst), [path])
            self.assertNotEqual(str(self.media), path)
            self.assertEqual(Path(path).read_bytes(), b"fixture")
            self.assertEqual(z.read("unchanged.bin"), bytes(range(256)))

    def test_repair(self):
        self.make(Path("/offline") / self.media.name, 128)
        assets = analyze(self.project, [self.root])
        out, _, pending = repair_drp(self.project, assets)
        self.assertEqual(pending, 0)
        self.assertEqual(drp.pool_paths(out), [str(self.media)])
        self.assertNotEqual(out, repair_drp(self.project, assets)[0])
        self.assertTrue(self.project.exists())

    def test_missing_never_moves(self):
        self.make(self.root/"absent.mov")
        result = organize(self.project, self.root/"out", mode="move", apply=True)
        self.assertTrue(result["parcial"])
        self.assertTrue(self.project.exists())

    def test_unknown_record(self):
        with self.assertRaises(ValueError):
            drp.unpack_clip(b"0099")

    def test_duplicate_names(self):
        self.assertFalse(drp.aliases(["/a/clip.mov", "/b/clip.mov"], ["/x/clip.mov"]))

    def test_prefer_organized_media(self):
        self.make(self.media)
        result = organize(self.project, self.root / "films", apply=True)
        old = Path(result["proyecto_destino"])
        old.write_bytes(self.project.read_bytes())
        found = analyze(old)
        repaired, _, pending = repair_drp(old, found)
        self.assertEqual(pending, 0)
        self.assertEqual(drp.pool_paths(repaired), [result["archivos"][1]["destino"]])
        self.assertEqual(drp.pool_paths(old), [str(self.media)])

    def test_changed_before_repair(self):
        self.make(self.media)
        preview = analyze(self.project)
        self.make(self.root / "another.mp4")
        with self.assertRaises(ValueError):
            repair_drp(self.project, preview)
        self.assertEqual(len(list(self.root.glob("*.drp"))), 1)
