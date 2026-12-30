"""La GUI Qt importa y construye la ventana sin pantalla (offscreen)."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Aislar la configuración persistente: las pruebas no tocan la real.
import tempfile as _tempfile
os.environ.setdefault(
    "ARCHIVA_SETTINGS_FILE",
    os.path.join(_tempfile.mkdtemp(prefix="archiva-tests-"),
                 "settings.ini"))

try:
    from PySide6.QtWidgets import QApplication
    from organizador.gui_qt import DropZone, MainWindow
    QT_OK = True
except Exception:  # PySide6 no instalado o sin librerías del sistema
    QT_OK = False


@unittest.skipUnless(QT_OK, "PySide6 no disponible")
class TestGuiQt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_ventana_y_demo(self):
        window = MainWindow()
        window.load_demo_data()
        self.assertEqual(window.table.rowCount(), 8)
        self.assertTrue(window.organize_button.isEnabled())
        window.close()

    def test_dropzone_acepta_formatos(self):
        zone = DropZone()
        self.assertTrue(zone.acceptDrops())
        zone.set_project("/tmp/x.drp")
        self.assertEqual(zone.project_path, "/tmp/x.drp")


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(QT_OK, "PySide6 no disponible")
class TestGuiQtV03(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_toggle_copiar_mover_cambia_boton_y_confirmacion(self):
        window = MainWindow()
        self.assertEqual(window.mode, "copy")
        self.assertIn("COPIAR", window.organize_button.text().upper())
        title_copy, body_copy = window._confirmation_text()
        self.assertIn("intactos", body_copy)
        window.mode_control.set_mode("move", animate=False)
        self.assertEqual(window.mode, "move")
        self.assertIn("MOVER", window.organize_button.text().upper())
        title_move, body_move = window._confirmation_text()
        self.assertIn("MOVER", title_move)
        self.assertIn("SALDRÁN", body_move)
        self.assertIn("deshacer", body_move.lower())
        window.mode_control.set_mode("copy", animate=False)
        self.assertIn("COPIAR", window.organize_button.text().upper())
        window.close()

    def test_cajon_apertura_animable(self):
        window = MainWindow()
        cabinet = window.drop_zone.cabinet
        self.assertEqual(cabinet.apertura, 0.0)
        cabinet.apertura = 0.5
        self.assertAlmostEqual(cabinet.apertura, 0.5)
        anim = cabinet.animate_to(1.0, duration=10)
        self.assertIsNotNone(anim)
        # Sin esperar la animación: el valor final se puede fijar directo.
        cabinet.apertura = 1.0
        self.assertEqual(cabinet.apertura, 1.0)
        window.close()

    def test_botones_con_hover_animado(self):
        window = MainWindow()
        for button in (window.analyze_button, window.organize_button):
            self.assertIsNotNone(button.graphicsEffect())
            button.simulate_hover(True)
            self.assertGreater(button.graphicsEffect().blurRadius(), 0)
            button.simulate_hover(False)
            self.assertEqual(button.graphicsEffect().blurRadius(), 0)
        window.close()


@unittest.skipUnless(QT_OK, "PySide6 no disponible")
class TestGuiQtV031(unittest.TestCase):
    """Ventana de finalización + Continuar vuelve al estado inicial."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _result(self, mode="copy"):
        return {
            "modo": mode,
            "manifest": "/tmp/Destino/MiProyecto/manifest.json",
            "proyecto_destino":
                "/tmp/Destino/MiProyecto/001 Proyecto/MiProyecto.prproj",
            "proyecto_tipo": "reenlazado",
            "proyecto_reenlazado":
                "/tmp/Destino/MiProyecto/001 Proyecto/MiProyecto.prproj",
            "resumen": {"total": 5, "por_estado": {
                "encontrado": 3, "ambiguo": 1, "faltante": 1}},
            "plan": {"destino": "/tmp/Destino/MiProyecto", "archivos": []},
            # Un solo proyecto destino: reenlazado en copiar, movido en
            # mover (sin copia "_ordenado" aparte).
            "archivos": [
                {"estado": "reenlazado" if mode == "copy" else "movido",
                 "categoria": "proyecto"},
                {"estado": "copiado" if mode == "copy" else "movido"},
                {"estado": "ya_en_destino"},
            ],
        }

    def test_dialogo_finalizacion_contenido(self):
        from organizador.gui_qt import CompletionDialog
        window = MainWindow()
        dialog = CompletionDialog(self._result(), "copy", parent=window)
        self.assertEqual(dialog.destination, "/tmp/Destino/MiProyecto")
        self.assertIn("/tmp/Destino/MiProyecto",
                      dialog.destination_label.text())
        self.assertIn("copiaron", dialog.message_label.text())
        self.assertIn("2 archivos copiados", dialog.counts_label.text())
        self.assertIn("1 ambiguo", dialog.counts_label.text())
        self.assertIn("1 faltante", dialog.counts_label.text())
        self.assertTrue(dialog.continue_button.isDefault())
        dialog_move = CompletionDialog(self._result("move"), "move",
                                       parent=window)
        self.assertIn("movieron", dialog_move.message_label.text())
        self.assertIn("2 archivos movidos",
                      dialog_move.counts_label.text())
        window.close()

    def test_abrir_carpeta_usa_ruta_correcta(self):
        import organizador.gui_qt as gui_qt
        window = MainWindow()
        dialog = gui_qt.CompletionDialog(self._result(), "copy",
                                          parent=window)
        opened = []
        original = gui_qt.open_path
        gui_qt.open_path = opened.append
        try:
            dialog.open_folder_button.click()
            dialog.manifest_button.click()
        finally:
            gui_qt.open_path = original
        self.assertEqual(opened, ["/tmp/Destino/MiProyecto",
                                  "/tmp/Destino/MiProyecto/manifest.json"])
        window.close()

    def test_continuar_resetea_y_conserva_carpetas(self):
        window = MainWindow()
        window.load_demo_data()
        window.mode_control.set_mode("move", animate=False)
        window._pending_result = (self._result("move"), "move")
        window._show_completion_dialog()
        dialog = window._completion_dialog
        self.assertIsNotNone(dialog)
        dialog.continue_button.click()
        self.app.processEvents()
        self.assertEqual(window.drop_zone.project_path, "")
        self.assertEqual(window.table.rowCount(), 0)
        self.assertFalse(window._preview_ready)
        self.assertFalse(window.organize_button.isEnabled())
        self.assertEqual(window.mode, "copy")
        self.assertIn("COPIAR", window.organize_button.text().upper())
        self.assertEqual(window.summary_label.text(), "sin analizar")
        # Carpetas de búsqueda y destino se conservan.
        self.assertEqual(window.search_folders,
                         ["~/Desktop", "~/Downloads"])
        self.assertEqual(window._dest_path, "~/ProyectosOrdenados")
        self.assertFalse(window.drop_zone.cabinet._ordenado)
        window.close()

    def test_flujo_organizar_completo_vuelve_a_inicio(self):
        import gzip
        import tempfile
        import time
        from pathlib import Path

        window = MainWindow()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "clip.mp4"
            video.write_bytes(b"video" * 100)
            xml = (f'<?xml version="1.0"?><PremiereData>'
                   f"<Media><FilePath>{video}</FilePath></Media>"
                   f"</PremiereData>")
            project = root / "MiProyecto.prproj"
            project.write_bytes(gzip.compress(xml.encode("utf-8")))
            dest = root / "salida"
            window.drop_zone.set_project(str(project), animate=False)
            window.add_search_folder(str(root))
            window.set_destination(str(dest))
            window._preview_ready = True
            # Sin QMessageBox: confirmación simulada aceptando.
            import organizador.gui_qt as gui_qt
            original_question = gui_qt.QMessageBox.question
            gui_qt.QMessageBox.question = staticmethod(
                lambda *a, **k: gui_qt.QMessageBox.StandardButton.Yes)
            try:
                window._organize()
                deadline = time.time() + 15
                while window._completion_dialog is None:
                    self.app.processEvents()
                    if time.time() > deadline:
                        self.fail("No apareció la ventana de finalización")
                    time.sleep(0.02)
            finally:
                gui_qt.QMessageBox.question = original_question
            dialog = window._completion_dialog
            self.assertIn("copiaron", dialog.message_label.text())
            self.assertTrue(
                (dest / "MiProyecto" / "manifest.json").is_file())
            dialog.continue_button.click()
            self.app.processEvents()
            # La ventana sigue viva, en estado inicial, lista para otro.
            self.assertEqual(window.drop_zone.project_path, "")
            self.assertEqual(window.table.rowCount(), 0)
            self.assertFalse(window.organize_button.isEnabled())
            self.assertEqual(window._dest_path, str(dest))
        window.close()


@unittest.skipUnless(QT_OK, "PySide6 no disponible")
class TestGuiQtV04Bandeja(unittest.TestCase):
    """Bandeja nueva: hover entreabre, leave cierra, estados sin pelear."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _cabinet(self):
        from organizador.gui_qt import CabinetWidget
        return CabinetWidget()

    def test_hover_entreabre_y_leave_cierra(self):
        cabinet = self._cabinet()
        self.assertEqual(cabinet.estado, "base")
        self.assertEqual(cabinet.panel_text, "LISTO PARA RECIBIR")
        self.assertEqual(cabinet.apertura, 0.0)
        cabinet.hover_enter()
        self.assertEqual(cabinet.estado, "hover")
        self.assertEqual(cabinet.panel_text, "SUÉLTALO AQUÍ")
        # La animación va hacia la apertura parcial de hover (0.40).
        self.assertIsNotNone(cabinet._anim)
        self.assertAlmostEqual(cabinet._anim.endValue(),
                               cabinet.APERTURA_HOVER)
        self.assertGreater(cabinet.APERTURA_HOVER, 0.3)
        self.assertLess(cabinet.APERTURA_HOVER, 0.55)
        cabinet.hover_leave()
        self.assertEqual(cabinet.estado, "base")
        self.assertEqual(cabinet.panel_text, "LISTO PARA RECIBIR")
        self.assertAlmostEqual(cabinet._anim.endValue(), 0.0)

    def test_dropzone_enter_leave_dispara_hover(self):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QEnterEvent
        zone = DropZone()
        zone.enterEvent(QEnterEvent(QPointF(10, 10), QPointF(10, 10),
                                    QPointF(10, 10)))
        self.assertEqual(zone.cabinet.estado, "hover")
        self.assertAlmostEqual(zone.cabinet._anim.endValue(),
                               zone.cabinet.APERTURA_HOVER)
        zone.leaveEvent(None)
        self.assertEqual(zone.cabinet.estado, "base")
        self.assertAlmostEqual(zone.cabinet._anim.endValue(), 0.0)

    def test_con_proyecto_leave_no_cierra(self):
        cabinet = self._cabinet()
        cabinet.set_loaded(True, "Prueba Videos.drp")
        cabinet.apertura = 1.0
        self.assertEqual(cabinet.estado, "cargado")
        self.assertEqual(cabinet.panel_text, "PRUEBA VIDEOS")
        cabinet.hover_enter()
        self.assertEqual(cabinet.estado, "cargado")
        cabinet.hover_leave()
        # Vuelve a abierto del todo, no se cierra con el proyecto dentro.
        self.assertEqual(cabinet.estado, "cargado")
        self.assertAlmostEqual(cabinet._anim.endValue(), 1.0)

    def test_drag_abre_mas_que_hover(self):
        cabinet = self._cabinet()
        cabinet.hover_enter()
        hover_target = cabinet._anim.endValue()
        cabinet.drag_enter()
        self.assertEqual(cabinet.estado, "drag")
        self.assertEqual(cabinet.panel_text, "SUELTA PARA CARGAR")
        self.assertGreater(cabinet._anim.endValue(), hover_target)
        self.assertAlmostEqual(cabinet._anim.endValue(),
                               cabinet.APERTURA_DRAG)
        cabinet.drag_leave()
        # Sigue el cursor encima: regresa a la apertura de hover.
        self.assertEqual(cabinet.estado, "hover")
        self.assertAlmostEqual(cabinet._anim.endValue(),
                               cabinet.APERTURA_HOVER)

    def test_hover_no_interrumpe_celebracion(self):
        cabinet = self._cabinet()
        cabinet.set_loaded(True, "MiProyecto.prproj")
        cabinet.apertura = 1.0
        cabinet.celebrate()
        self.assertEqual(cabinet.estado, "celebrando")
        self.assertEqual(cabinet.panel_text, "ORDENADO ✓")
        anim = cabinet._anim
        cabinet.hover_enter()
        cabinet.hover_leave()
        self.assertEqual(cabinet.estado, "celebrando")
        self.assertIs(cabinet._anim, anim)  # no se pisó la animación

    def test_reset_deja_cerrada_y_texto_inicial(self):
        window = MainWindow()
        window.load_demo_data()
        cabinet = window.drop_zone.cabinet
        self.assertEqual(cabinet.estado, "cargado")
        window.reset_to_initial_state()
        self.assertEqual(cabinet.estado, "base")
        self.assertEqual(cabinet.panel_text, "LISTO PARA RECIBIR")
        self.assertFalse(cabinet._loaded)
        self.assertFalse(cabinet._ordenado)
        self.assertAlmostEqual(cabinet._anim.endValue(), 0.0)
        window.close()

    def test_botones_integrados_en_la_bandeja(self):
        cabinet = self._cabinet()
        self.assertEqual([b.kind for b in cabinet.badge_buttons],
                         ["pr", "ae", "davinci", "carpeta"])
        for button in cabinet.badge_buttons:
            self.assertTrue(button.toolTip())
            self.assertIsNotNone(button.graphicsEffect())  # glow hover


@unittest.skipUnless(QT_OK, "PySide6 no disponible")
class TestGuiQtV05(unittest.TestCase):
    """v0.5: casilla eliminar original, rejilla y luz volumétrica."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_casilla_desmarcada_y_confirmacion(self):
        window = MainWindow()
        checkbox = window.delete_original_checkbox
        self.assertFalse(checkbox.isChecked())       # nunca sola
        self.assertTrue(checkbox.isEnabled())
        self.assertIn("papelera", checkbox.text())
        window.drop_zone.set_project("/tmp/Origen/MiProyecto.drp",
                                     animate=False)
        _title, body = window._confirmation_text()
        self.assertIn("intactos", body)
        self.assertNotIn("papelera", body)
        checkbox.setChecked(True)
        _title, body = window._confirmation_text()
        self.assertIn("papelera", body)
        self.assertIn("/tmp/Origen/MiProyecto.drp", body)
        self.assertIn("un solo proyecto", body)
        window.close()

    def test_mover_deshabilita_casilla_y_reset_desmarca(self):
        window = MainWindow()
        window.delete_original_checkbox.setChecked(True)
        window.mode_control.set_mode("move", animate=False)
        self.assertFalse(window.delete_original_checkbox.isEnabled())
        self.assertFalse(window.delete_original_checkbox.isChecked())
        window.mode_control.set_mode("copy", animate=False)
        self.assertTrue(window.delete_original_checkbox.isEnabled())
        window.delete_original_checkbox.setChecked(True)
        window.reset_to_initial_state()
        self.assertFalse(window.delete_original_checkbox.isChecked())
        self.assertTrue(window.delete_original_checkbox.isEnabled())
        window.close()

    def test_rejilla_botones_verticales_uniformes(self):
        window = MainWindow()
        cabinet = window.drop_zone.cabinet
        sizes = {(b.width(), b.height()) for b in cabinet.badge_buttons}
        self.assertEqual(sizes, {(50, 62)})
        # Acciones de la derecha con la misma altura que el segmentado.
        self.assertEqual(window.analyze_button.height(), 36)
        self.assertEqual(window.organize_button.height(), 36)
        self.assertEqual(window.mode_control.height(), 36)
        window.close()

    def test_luz_volumetrica_respiro_y_polvo(self):
        from organizador.gui_qt import CabinetWidget
        cabinet = CabinetWidget()
        self.assertTrue(hasattr(cabinet, "respiro"))
        self.assertGreater(len(cabinet._dust), 10)
        cabinet.respiro = 0.7
        self.assertAlmostEqual(cabinet.respiro, 0.7)
        # Pintar en hover/cargado no truena (haz + polvo + fundido).
        cabinet.hover_enter()
        cabinet.apertura = cabinet.APERTURA_HOVER
        cabinet.grab()
        cabinet.set_loaded(True, "Prueba Videos.drp")
        cabinet.apertura = 1.0
        cabinet.grab()
        self.assertEqual(cabinet.panel_text, "PRUEBA VIDEOS")


@unittest.skipUnless(QT_OK, "PySide6 no disponible")
class TestGuiQtV051(unittest.TestCase):
    """v0.5.1: textos largos resumidos, luz difuminada, Montserrat."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    LONG_NAME = (
        "Plantilla reels cliente ejemplo campana temporada alta version "
        "final revisada con correcciones para entregar el lunes 2026--"
        "copia-de-seguridad-antes-de-exportar-verticales.prproj")
    LONG_PATH = (
        "/Users/ejemplo/Library/CloudStorage/ProveedorNube-"
        "cuenta@correo.example/.atajos/identificador-largo-ejemplo/"
        "Cliente Ejemplo/Recursos/Adobe Premiere Pro Auto-Save/")

    def test_nombre_y_ruta_largos_se_resumen_sin_descuadrar(self):
        window = MainWindow()
        window.resize(1120, 800)
        window.show()
        self.app.processEvents()
        zone = window.drop_zone
        height_before = zone.height()
        title_h = zone.title_label.height()
        detail_h = zone.detail_label.height()
        path = self.LONG_PATH + self.LONG_NAME
        self.assertGreater(len(path), 200)
        zone.set_project(path, animate=False)
        self.app.processEvents()
        # Una línea resumida con elipsis, conserva inicio y extensión.
        shown = zone.title_label.text()
        self.assertIn("…", shown)
        self.assertTrue(shown.startswith("Plantilla reels"))
        self.assertTrue(shown.endswith(".prproj"))
        self.assertNotIn("\n", shown)
        detail = zone.detail_label.text()
        self.assertIn("…", detail)
        self.assertNotIn("\n", detail)
        self.assertLess(len(detail), 60)
        # Tooltip con nombre y ruta completos.
        self.assertIn(path, zone.title_label.toolTip())
        self.assertIn(path, zone.detail_label.toolTip())
        self.assertEqual(zone.title_label.full_text, self.LONG_NAME)
        # Geometría intacta: ni crece la zona ni se solapan los botones.
        self.assertEqual(zone.height(), height_before)
        self.assertEqual(zone.title_label.height(), title_h)
        self.assertEqual(zone.detail_label.height(), detail_h)
        cabinet_bottom = zone.cabinet.geometry().bottom()
        self.assertLessEqual(cabinet_bottom,
                             zone.title_label.geometry().top())
        self.assertLessEqual(zone.title_label.geometry().bottom(),
                        zone.detail_label.geometry().top())
        # Panel superior también resumido.
        cabinet = zone.cabinet
        cabinet._panel_shown = cabinet.panel_text
        panel_shown = cabinet._panel_display_text(214)
        self.assertIn("…", panel_shown)
        window.close()

    def test_destino_y_carpetas_largos_resumidos_con_tooltip(self):
        window = MainWindow()
        window.show()
        self.app.processEvents()
        dest = ("/Users/ejemplo/Proyectos Ordenados/Cliente Ejemplo/"
                "Campana temporada alta 2026/Entrega final revisada")
        window.set_destination(dest)
        self.app.processEvents()
        self.assertIn("…", window.dest_label.text())
        self.assertEqual(window.dest_label.toolTip(), dest)
        self.assertEqual(window._dest_path, dest)
        folder = ("/Users/ejemplo/Descargas/Recursos compartidos del "
                  "cliente ejemplo con nombre muy largo para probar")
        window.add_search_folder(folder)
        # Las carpetas por defecto (Escritorio/Descargas) van primero.
        item = window.folders_list.item(window.folders_list.count() - 1)
        self.assertEqual(item.toolTip(), folder)
        self.assertLess(len(item.text()), len(folder))
        window.close()

    def test_identidad_y_tipografia_del_sistema(self):
        from organizador.gui_qt import load_montserrat
        self.assertTrue(load_montserrat())
        window = MainWindow()
        window.load_demo_data()
        window.show()
        self.app.processEvents()
        from PySide6.QtGui import QFontDatabase
        system = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
        self.assertEqual(window.header_title.font().family(), "Montserrat")
        self.assertEqual(window.status_label.font().family(), system)
        self.assertEqual(window.table.item(0, 2).font().family(), system)
        for button in (window.analyze_button, window.organize_button,
                       window.mode_control.copy_button):
            self.assertNotEqual(button.font().family(), "Montserrat")
        window.close()

    def test_luz_difuminada_sin_bordes_duros(self):
        from organizador.gui_qt import CabinetWidget
        cabinet = CabinetWidget()
        cabinet.hover_enter()
        cabinet.apertura = cabinet.APERTURA_HOVER
        image = cabinet.grab().toImage()
        self.assertFalse(image.isNull())
        # La capa de luz cacheada se apaga en los bordes (sin corte).
        from PySide6.QtCore import QRectF
        body = QRectF(5, 5, cabinet.width() - 10, cabinet.height() - 10)
        layer = cabinet._render_light_layer(body, 90.0, 0.4, 0.75)
        for x, y in ((2, 2), (layer.width() - 3, 2),
                     (2, layer.height() - 3),
                     (layer.width() - 3, layer.height() - 3)):
            self.assertLess(layer.pixelColor(x, y).alpha(), 12)
        # Y sí hay luz en el centro de la abertura.
        center_alpha = layer.pixelColor(layer.width() // 2, 110).alpha()
        self.assertGreater(center_alpha, 20)


@unittest.skipUnless(QT_OK, "PySide6 no disponible")
class TestArchivaV06(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_nombre_archiva_visible(self):
        from organizador.gui_qt import APP_NAME, VERSION
        window = MainWindow()
        self.assertEqual(APP_NAME, "Archiva")
        self.assertIn(VERSION, ("0.6", "0.7", "0.7.1", "0.10.6"))
        self.assertTrue(window.windowTitle().startswith("Archiva"))
        self.assertIn("ARCHIV", window.header_title.text())
        self.assertIn("DaVinci Resolve", window.header_subtitle.text())
        window.close()

    def test_cristal_radios_y_translucidez(self):
        from organizador.gui_qt import (GLASS_MAIN_RADIUS, GLASS_PANEL_RADIUS,
                                       GlassFrame, macos_style)
        self.assertGreaterEqual(GLASS_MAIN_RADIUS, 28)
        self.assertGreaterEqual(GLASS_PANEL_RADIUS, 24)
        self.assertNotEqual(macos_style.stylesheet(True), macos_style.stylesheet(False))
        self.assertIn("QPushButton#cta", macos_style.stylesheet(True))
        window = MainWindow()
        self.assertIsInstance(window.glass_panel, GlassFrame)
        self.assertEqual(window.glass_panel.glass_radius, GLASS_MAIN_RADIUS)
        self.assertIsInstance(window.drop_zone, GlassFrame)
        window.show()
        self.app.processEvents()
        self.assertFalse(window.grab().isNull())
        window.close()

    def test_cli_y_manifest_dicen_archiva(self):
        from organizador.cli import build_parser
        help_text = build_parser().format_help()
        self.assertIn("Archiva", help_text)
        self.assertNotIn("Organizador de Proyectos", help_text)


class TestCristalNativo(unittest.TestCase):
    """Lógica de selección/fallback del cristal nativo (sin Mac/Windows)."""

    def test_seleccion_macos(self):
        from organizador.native_glass import choose_macos_backend
        self.assertEqual(choose_macos_backend(True, True, "darwin"),
                         "liquid-glass")
        self.assertEqual(choose_macos_backend(False, True, "darwin"),
                         "visual-effect")
        self.assertEqual(choose_macos_backend(True, False, "darwin"),
                         "painted")
        self.assertEqual(choose_macos_backend(True, True, "linux"),
                         "painted")

    def test_seleccion_windows_y_escape(self):
        from organizador.native_glass import (choose_windows_backend,
                                              glass_enabled,
                                              glass_potential)
        self.assertEqual(choose_windows_backend(True, "win32"),
                         "windows-acrylic")
        self.assertEqual(choose_windows_backend(True, "darwin"), "painted")
        self.assertFalse(glass_enabled({"ARCHIVA_GLASS": "0"}))
        self.assertTrue(glass_enabled({}))
        self.assertFalse(glass_potential({"ARCHIVA_GLASS": "0"}, "darwin"))
        self.assertFalse(glass_potential({}, "linux"))

    def test_apply_nunca_truena_y_cae_a_pintado(self):
        from organizador import native_glass
        result = native_glass.apply_native_glass(object())
        self.assertFalse(result.applied)
        self.assertEqual(result.backend, "painted")


@unittest.skipUnless(QT_OK, "PySide6 no disponible")
class TestArchivaV07(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_version_07(self):
        from organizador.gui_qt import VERSION
        self.assertEqual(VERSION, "0.10.6")

    def test_animaciones_ambientales_pausan_sin_actividad(self):
        window = MainWindow()
        window.show()
        self.app.processEvents()
        window._set_ambient_active(False)
        self.assertFalse(window.ambient_active)
        self.assertFalse(window.drop_zone.cabinet.ambient_active)
        window._set_ambient_active(True)
        self.assertTrue(window.ambient_active)
        self.assertTrue(window.drop_zone.cabinet.ambient_active)
        window.hide()
        self.app.processEvents()
        self.assertFalse(window.ambient_active)
        window.close()

    def test_fondo_cacheado_y_efectos_apagados_en_reposo(self):
        window = MainWindow()
        window.resize(1180, 880)
        window.show()
        self.app.processEvents()
        background = window.centralWidget()
        first = background._background_pixmap()
        self.assertIs(first, background._background_pixmap())
        # Efectos gráficos apagados en reposo (sin pase fuera de pantalla).
        self.assertFalse(window.organize_button.graphicsEffect().isEnabled())
        window.organize_button.simulate_hover(True)
        self.assertTrue(window.organize_button.graphicsEffect().isEnabled())
        window.organize_button.simulate_hover(False)
        self.assertFalse(window.organize_button.graphicsEffect().isEnabled())
        self.assertFalse(window._chip_shadow.isEnabled())
        window.close()

    def test_filas_una_sola_animacion(self):
        window = MainWindow()
        window.load_demo_data()
        rows = [("encontrado", "video", f"clip{i}.mp4",
                 f"003 Recursos/Video/clip{i}.mp4") for i in range(6)]
        window._populate(rows, animate=True)
        self.assertEqual(len(window._row_anims), 1)
        window.finish_row_animations()
        self.assertEqual(window._row_anims, [])
        self.assertEqual(window.table.rowHeight(0), 34)
        window.close()


@unittest.skipUnless(QT_OK, "PySide6 no disponible")
class TestArchivaV08Configuracion(unittest.TestCase):
    """Pantalla de configuración completa (v0.8)."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _window(self, tmp):
        from pathlib import Path
        from organizador.app_settings import SettingsStore
        store = SettingsStore(Path(tmp) / "settings.ini")
        return MainWindow(settings_store=store), store

    def test_ajustes_persisten_y_se_recargan(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            window, store = self._window(tmp)
            window.update_setting("glass_opacity", 72)
            window.update_setting("light_intensity", 130)
            window.update_setting("ambiguous_mode", "ask")
            window.update_setting("confirm_move", False)
            reloaded = store.load()
            self.assertEqual(reloaded.glass_opacity, 72)
            self.assertEqual(reloaded.light_intensity, 130)
            self.assertEqual(reloaded.ambiguous_mode, "ask")
            self.assertFalse(reloaded.confirm_move)
            self.assertTrue(reloaded.confirm_trash)
            window.close()
            # Una ventana nueva con el mismo almacén los aplica.
            window2, _ = self._window(tmp)
            self.assertEqual(window2.settings.glass_opacity, 72)
            self.assertAlmostEqual(
                window2.centralWidget().glass_opacity, 0.72)
            self.assertAlmostEqual(
                window2.drop_zone.cabinet.light_intensity, 1.30)
            window2.close()

    def test_boton_engranaje_y_pantalla(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            window, _ = self._window(tmp)
            self.assertEqual(window.settings_button.toolTip(),
                             "Configuración")
            window.open_settings()
            dialog = window._settings_dialog
            self.assertIsNotNone(dialog)
            self.assertIn("0.10.6", dialog.about_label.text())
            self.assertTrue(dialog.glass_radio.isChecked())
            self.assertTrue(dialog.opacity_slider.isEnabled())
            self.assertFalse(window.delete_original_checkbox.isChecked())
            dialog.done_button.click()
            self.app.processEvents()
            window.close()

    def test_slider_opacidad_en_vivo_y_opaco_lo_deshabilita(self):
        import tempfile
        import organizador.gui_qt as gui_qt
        with tempfile.TemporaryDirectory() as tmp:
            window, _ = self._window(tmp)
            background = window.centralWidget()
            veil_before = background.veil_alpha()
            window.open_settings()
            dialog = window._settings_dialog
            dialog.opacity_slider.setValue(90)
            self.app.processEvents()
            self.assertEqual(window.settings.glass_opacity, 90)
            self.assertGreater(background.veil_alpha(), veil_before)
            self.assertAlmostEqual(window.glass_panel.glass_opacity, 0.90)
            # Mínimo legible a 0%.
            dialog.opacity_slider.setValue(0)
            self.assertGreaterEqual(background.veil_alpha(), 28)
            # Modo opaco: quita cristal nativo (mock) y apaga el slider.
            removed = []
            original = gui_qt.native_glass.remove_native_glass
            gui_qt.native_glass.remove_native_glass = \
                lambda w: removed.append(w) or True
            try:
                window._glass_backend = "liquid-glass"
                dialog.opaque_radio.setChecked(True)
                self.app.processEvents()
            finally:
                gui_qt.native_glass.remove_native_glass = original
            self.assertEqual(removed, [window, dialog])
            self.assertTrue(background.opaque_mode)
            self.assertTrue(window.glass_panel.opaque_mode)
            self.assertFalse(dialog.opacity_slider.isEnabled())
            dialog.done_button.click()
            window.close()

    def test_intensidad_luz_en_vivo(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            window, _ = self._window(tmp)
            window.open_settings()
            dialog = window._settings_dialog
            dialog.light_slider.setValue(40)
            self.app.processEvents()
            self.assertAlmostEqual(
                window.drop_zone.cabinet.light_intensity, 0.40)
            dialog.done_button.click()
            window.close()

    def test_modo_defecto_al_arrancar_y_continuar_copiar(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            window, store = self._window(tmp)
            window.update_setting("default_mode", "move")
            window.close()
            window2, _ = self._window(tmp)
            self.assertEqual(window2.mode, "move")
            # Continuar/reset siempre regresa a Copiar por seguridad.
            window2.reset_to_initial_state()
            self.assertEqual(window2.mode, "copy")
            self.assertFalse(
                window2.delete_original_checkbox.isChecked())
            window2.close()

    def test_carpetas_y_destino_recordados(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            window, _ = self._window(tmp)
            window.add_search_folder("/tmp/buscar-aqui")
            window.set_destination("/tmp/destino-recordado")
            window.close()
            window2, _ = self._window(tmp)
            self.assertIn("/tmp/buscar-aqui", window2.search_folders)
            self.assertEqual(window2._dest_path, "/tmp/destino-recordado")
            window2.reset_folder_defaults()
            self.assertEqual(window2.search_folders,
                             ["~/Desktop", "~/Downloads"])
            self.assertEqual(window2._dest_path, "")
            window2.close()

    def test_confirmaciones_seguridad_respetadas(self):
        import tempfile
        import organizador.gui_qt as gui_qt
        with tempfile.TemporaryDirectory() as tmp:
            window, _ = self._window(tmp)
            self.assertTrue(window._needs_confirmation("move", False))
            self.assertTrue(window._needs_confirmation("copy", True))
            self.assertFalse(window._needs_confirmation("copy", False))
            window.update_setting("confirm_move", False)
            window.update_setting("confirm_trash", False)
            self.assertFalse(window._needs_confirmation("move", False))
            self.assertFalse(window._needs_confirmation("copy", True))
            # Sin confirmación, organizar no pregunta nada.
            window.drop_zone.set_project(__file__, animate=False)
            window.set_destination("/tmp/destino-x")
            window.mode_control.set_mode("move", animate=False)
            started = []
            window._start_organize = \
                lambda *a: started.append(a)
            original = gui_qt.QMessageBox.question
            gui_qt.QMessageBox.question = staticmethod(
                lambda *a, **k: self.fail("No debía preguntar"))
            try:
                window._organize()
            finally:
                gui_qt.QMessageBox.question = original
            self.assertEqual(len(started), 1)
            window.close()

    def test_ambiguo_preguntar_elige_y_cancelar_no_organiza(self):
        import tempfile
        from organizador.models import AssetReference
        with tempfile.TemporaryDirectory() as tmp:
            window, _ = self._window(tmp)
            asset = AssetReference(
                original_path="/regado/clip.mp4", status="ambiguo",
                candidates=["/a/clip.mp4", "/b/clip.mp4"])
            done = []
            window._ask_ambiguous([asset], {}, done.append)
            dialog = window._ambiguous_dialog
            self.assertIsNotNone(dialog)
            dialog.candidate_radios[1].setChecked(True)
            dialog.use_button.click()
            self.app.processEvents()
            self.assertEqual(done, [{"/regado/clip.mp4": "/b/clip.mp4"}])
            # Cancelar: no se llama a organizar.
            done.clear()
            window._ask_ambiguous([asset], {}, done.append)
            window._ambiguous_dialog.cancel_button.click()
            self.app.processEvents()
            self.assertEqual(done, [])
            self.assertIn("cancelada", window.status_label.text())
            window.close()

    def test_ambiguo_elegido_se_organiza_en_el_nucleo(self):
        import gzip
        import tempfile
        from pathlib import Path
        from organizador.service import organize
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            chosen_dir = root / "buena"
            other_dir = root / "otra"
            chosen_dir.mkdir()
            other_dir.mkdir()
            (chosen_dir / "clip.mp4").write_bytes(b"bueno" * 50)
            (other_dir / "clip.mp4").write_bytes(b"otro" * 50)
            missing = root / "regado" / "clip.mp4"
            xml = (f'<?xml version="1.0"?><PremiereData>'
                   f"<Media><FilePath>{missing}</FilePath></Media>"
                   f"</PremiereData>")
            project = root / "P.prproj"
            project.write_bytes(gzip.compress(xml.encode("utf-8")))
            result = organize(
                project, root / "salida", [chosen_dir, other_dir],
                apply=True, mode="copy",
                ambiguous_choices={str(missing): str(chosen_dir / "clip.mp4")})
            self.assertEqual(result["ambiguos_resueltos"], 1)
            copied = (root / "salida" / "P" / "003 Recursos" / "Video"
                      / "clip.mp4")
            self.assertEqual(copied.read_bytes(), b"bueno" * 50)
            self.assertTrue((root / "salida" / "P"
                             / "manifest.json").is_file())

    def test_reducir_animaciones(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            window, _ = self._window(tmp)
            window.show()
            self.app.processEvents()
            window.update_setting("reduce_animations", True)
            self.assertFalse(window.ambient_active)
            self.assertFalse(window.drop_zone.cabinet.ambient_active)
            cabinet = window.drop_zone.cabinet
            self.assertIsNone(cabinet.animate_to(0.4))
            self.assertAlmostEqual(cabinet.apertura, 0.4)
            window._populate(
                [("encontrado", "video", "a.mp4", "x/a.mp4")],
                animate=True)
            self.assertEqual(window._row_anims, [])
            window.close()

    def test_restablecer_vuelve_a_defectos(self):
        import tempfile
        import organizador.gui_qt as gui_qt
        with tempfile.TemporaryDirectory() as tmp:
            window, store = self._window(tmp)
            window.update_setting("glass_opacity", 95)
            window.update_setting("window_mode", "opaque")
            window.update_setting("reduce_animations", True)
            window.open_settings()
            dialog = window._settings_dialog
            original = gui_qt.QMessageBox.question
            gui_qt.QMessageBox.question = staticmethod(
                lambda *a, **k: gui_qt.QMessageBox.StandardButton.Yes)
            try:
                dialog.reset_button.click()
            finally:
                gui_qt.QMessageBox.question = original
            self.app.processEvents()
            self.assertEqual(window.settings.glass_opacity, 45)
            self.assertEqual(window.settings.window_mode, "glass")
            self.assertFalse(window.settings.reduce_animations)
            self.assertEqual(store.load().glass_opacity, 45)
            self.assertTrue(dialog.glass_radio.isChecked())
            self.assertFalse(
                window.delete_original_checkbox.isChecked())
            dialog.done_button.click()
            window.close()
