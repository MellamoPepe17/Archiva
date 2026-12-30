import os
import tempfile
import unittest
from pathlib import Path

from organizador.service import organize, analyze, review_snapshot
from organizador.organizer import undo, apply_plan, build_plan
from organizador.scanner import build_index
from organizador.updates import newer


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "clip.mov"
        self.file.write_bytes(b"video")
        self.project = self.root / "Spot.aepx"
        self.project.write_text(f"<root><media>{self.file}</media></root>")
        self.out = self.root / "archivo"

    def test_history(self):
        first = organize(self.project, self.out, apply=True)
        before = Path(first["manifest"]).read_bytes()
        second = organize(self.project, self.out, apply=True)
        self.assertNotEqual(first["manifest"], second["manifest"])
        self.assertEqual(Path(first["manifest"]).read_bytes(), before)

    def test_same_size_edit(self):
        result = organize(self.project, self.out, apply=True)
        target = Path(result["archivos"][1]["destino"])
        target.write_bytes(b"other")
        os.utime(target, (1000, 1000))
        self.assertTrue(undo(result["manifest"])["omitidos"])
        self.assertEqual(target.read_bytes(), b"other")

    def test_collision_after_preview(self):
        plan = build_plan(self.project, analyze(self.project), self.out)
        target = Path(plan.items[0].destination)
        target.parent.mkdir(parents=True)
        target.write_text("protected")
        with self.assertRaises(FileExistsError):
            apply_plan(plan)
        self.assertEqual(target.read_text(), "protected")

    def test_changed_review(self):
        snapshot = review_snapshot(analyze(self.project))
        self.project.write_text("<root/>")
        with self.assertRaises(ValueError):
            organize(self.project, self.out, apply=True, mode="move", reviewed=snapshot)
        self.assertFalse(self.out.exists())

    def test_index(self):
        self.assertEqual(build_index([self.root, self.root], wanted={"clip.mov"}),
                         {"clip.mov": [self.file]})

    def test_abort(self):
        with self.assertRaises(InterruptedError):
            organize(self.project, self.out, apply=True, cancelled=lambda: True)
        self.assertFalse(self.out.exists())

    def test_versions(self):
        self.assertTrue(newer("v999.0.0"))
        for tag in ("v0.0.1", "latest", "v999.0.1-beta", "v99.0.1/other"):
            self.assertFalse(newer(tag))

    def test_filters(self):
        from PySide6.QtWidgets import QApplication
        from organizador.gui_qt import MainWindow
        from organizador.app_settings import SettingsStore
        app = QApplication.instance() or QApplication([])
        w = MainWindow(SettingsStore(str(self.root / "prefs.ini")))
        w.load_demo_data()
        w.issues.setChecked(True)
        self.assertEqual(sum(not w.table.isRowHidden(i) for i in range(8)), 2)
        w.search.setText("zzzzz")
        w._filter()
        self.assertFalse(w.empty.isHidden())
        w._populate([("localizado", "video", "clip.mov", "/media")] * 1000)
        self.assertFalse(w._row_anims)
        w.close()
