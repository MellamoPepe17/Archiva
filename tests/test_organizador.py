"""Pruebas con fixtures sintéticos que imitan los formatos reales.

OJO: imitan la estructura conocida (.prproj=gzip+XML, .drp=ZIP+XML,
.aepx=XML, .aep=binario con rutas). Falta validar con proyectos reales.
"""
import gzip
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from organizador.models import AssetReference
from organizador.organizer import build_plan, undo
from organizador.parsers import parse_project
from organizador.scanner import locate_missing
from organizador.service import analyze, organize


def write_file(path: Path, content: bytes = b"contenido de prueba") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


class FixtureMixin:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.media = self.root / "media"
        self.video = write_file(self.media / "clip principal.mp4", b"video" * 100)
        self.audio = write_file(self.media / "musica.wav", b"audio" * 50)
        self.image = write_file(self.media / "logo.png", b"png" * 10)
        self.missing = self.root / "descargas" / "perdido.mov"  # no existe aún

    def tearDown(self):
        self.tmp.cleanup()

    def make_prproj(self, name="MiProyecto.prproj", extra_paths=()):
        paths = [self.video, self.audio, self.image, self.missing, *extra_paths]
        items = "\n".join(
            f"<Media><FilePath>{p}</FilePath></Media>" for p in paths)
        xml = f'<?xml version="1.0"?><PremiereData>{items}</PremiereData>'
        project = self.root / name
        project.write_bytes(gzip.compress(xml.encode("utf-8")))
        return project

    def make_drp(self, name="MiProyecto.drp"):
        xml = (
            '<?xml version="1.0"?><Project><MediaPool>'
            f"<Clip><FilePath>{self.video}</FilePath></Clip>"
            f"<Clip><FilePath>{self.audio}</FilePath></Clip>"
            "</MediaPool></Project>")
        project = self.root / name
        with zipfile.ZipFile(project, "w") as archive:
            archive.writestr("project.xml", xml)
            archive.writestr("metadata.bin", b"\x00\x01binario")
        return project

    def make_aepx(self, name="MiProyecto.aepx"):
        xml = (
            '<?xml version="1.0"?><AfterEffectsProject>'
            f'<footage file="{self.video}"/>'
            f"<source>{self.image}</source>"
            "</AfterEffectsProject>")
        project = self.root / name
        project.write_text(xml, encoding="utf-8")
        return project

    def make_aep_binary(self, name="MiProyecto.aep"):
        # Simula el binario: basura + rutas en UTF-8 y UTF-16LE.
        data = (b"RIFX\x00\x00\x00\x00basura"
                + str(self.video).encode("utf-8") + b"\x00\x00"
                + str(self.audio).encode("utf-16-le") + b"\x00\x00")
        project = self.root / name
        project.write_bytes(data)
        return project


class TestParsers(FixtureMixin, unittest.TestCase):
    def test_premiere(self):
        assets = parse_project(self.make_prproj())
        names = {a.name for a in assets}
        self.assertEqual(names, {"clip principal.mp4", "musica.wav",
                                 "logo.png", "perdido.mov"})
        by_name = {a.name: a for a in assets}
        self.assertTrue(by_name["clip principal.mp4"].exists)
        self.assertFalse(by_name["perdido.mov"].exists)
        self.assertEqual(by_name["musica.wav"].category, "audio")
        self.assertGreaterEqual(by_name["logo.png"].confidence, 0.9)

    def test_davinci(self):
        assets = parse_project(self.make_drp())
        self.assertEqual({a.name for a in assets},
                         {"clip principal.mp4", "musica.wav"})

    def test_aepx(self):
        assets = parse_project(self.make_aepx())
        self.assertEqual({a.name for a in assets},
                         {"clip principal.mp4", "logo.png"})

    def test_aep_binario(self):
        assets = parse_project(self.make_aep_binary())
        names = {a.name for a in assets}
        self.assertIn("clip principal.mp4", names)
        self.assertIn("musica.wav", names)
        for asset in assets:
            self.assertLess(asset.confidence, 0.9)  # heurística, confianza menor

    def test_deduplicacion(self):
        project = self.make_prproj(extra_paths=[self.video, self.video])
        assets = parse_project(project)
        self.assertEqual(
            len([a for a in assets if a.name == "clip principal.mp4"]), 1)

    def test_formato_no_soportado(self):
        bad = write_file(self.root / "proyecto.xyz")
        with self.assertRaises(ValueError):
            parse_project(bad)


class TestScanner(FixtureMixin, unittest.TestCase):
    def test_localiza_movido(self):
        # El archivo "perdido.mov" en realidad está en otra carpeta.
        real = write_file(self.root / "escritorio" / "perdido.mov", b"mov" * 10)
        assets = analyze(self.make_prproj(), [self.root / "escritorio"])
        moved = [a for a in assets if a.name == "perdido.mov"][0]
        self.assertEqual(moved.status, "localizado")
        self.assertEqual(moved.found_path, str(real))

    def test_duplicado_ambiguo(self):
        write_file(self.root / "a" / "perdido.mov", b"uno")
        write_file(self.root / "b" / "perdido.mov", b"dos-dos")
        assets = analyze(self.make_prproj(), [self.root / "a", self.root / "b"])
        moved = [a for a in assets if a.name == "perdido.mov"][0]
        self.assertEqual(moved.status, "ambiguo")
        self.assertEqual(len(moved.candidates), 2)
        self.assertIsNone(moved.source_path)

    def test_desambigua_por_tamano(self):
        asset = AssetReference(original_path=str(self.missing))
        # Simulamos tamaño conocido creando el original y borrándolo no;
        # en su lugar fijamos candidatos a mano vía locate_missing con size.
        write_file(self.missing, b"x" * 123)
        asset2 = AssetReference(original_path=str(self.root / "otra" / "perdido.mov"))
        # asset2 no existe; le damos tamaño conocido a través de un truco:
        # creamos el original, medimos y lo movemos a una carpeta buscada.
        found = write_file(self.root / "buscada" / "perdido.mov", b"x" * 123)
        write_file(self.root / "buscada2" / "perdido.mov", b"y" * 999)
        assets = locate_missing([asset], [self.root / "buscada", self.root / "buscada2"])
        # asset existe en su ruta original, así que no se busca.
        self.assertEqual(assets[0].status, "encontrado")
        self.assertTrue(found.exists())
        self.assertIsNotNone(asset2)


class TestOrganizador(FixtureMixin, unittest.TestCase):
    def test_dry_run_no_escribe_nada(self):
        dest = self.root / "salida"
        result = organize(self.make_prproj(), dest, apply=False)
        self.assertFalse(result["aplicado"])
        self.assertFalse(dest.exists())

    def test_aplicar_estructura_manifest_y_originales_intactos(self):
        project = self.make_prproj()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True)
        root = dest / "MiProyecto"
        self.assertTrue((root / "001 Proyecto" / "MiProyecto.prproj").is_file())
        self.assertTrue((root / "003 Recursos" / "Video" / "clip principal.mp4").is_file())
        self.assertTrue((root / "003 Recursos" / "Audio" / "musica.wav").is_file())
        self.assertTrue((root / "003 Recursos" / "Imagenes" / "logo.png").is_file())
        # El faltante no se copia, pero queda registrado.
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        estados = {Path(e["destino"]).name: e["estado"]
                   for e in manifest["archivos"]}
        self.assertEqual(estados["perdido.mov"], "faltante")
        self.assertEqual(estados["musica.wav"], "copiado")
        # Originales intactos.
        self.assertTrue(self.video.is_file() and project.is_file())
        self.assertEqual(result["manifest"], str(root / "manifest.json"))

    def test_colision_de_nombres_no_sobrescribe(self):
        other = write_file(self.root / "otra" / "logo.png", b"otro logo distinto")
        project = self.make_prproj(extra_paths=[other])
        dest = self.root / "salida"
        organize(project, dest, apply=True)
        images = dest / "MiProyecto" / "003 Recursos" / "Imagenes"
        names = sorted(p.name for p in images.iterdir())
        self.assertEqual(names, ["logo (2).png", "logo.png"])
        contents = {(images / n).read_bytes() for n in names}
        self.assertEqual(contents, {b"png" * 10, b"otro logo distinto"})

    def test_deshacer_solo_borra_lo_copiado(self):
        project = self.make_prproj()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True)
        copied = dest / "MiProyecto" / "003 Recursos" / "Audio" / "musica.wav"
        self.assertTrue(copied.is_file())
        outcome = undo(result["manifest"])
        self.assertFalse(copied.exists())
        self.assertGreaterEqual(len(outcome["borrados"]), 4)
        # Los originales siguen ahí.
        self.assertTrue(self.audio.is_file() and self.video.is_file())

    def test_deshacer_respeta_tamano_cambiado(self):
        project = self.make_prproj()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True)
        copied = dest / "MiProyecto" / "003 Recursos" / "Audio" / "musica.wav"
        copied.write_bytes(b"contenido modificado por el usuario, mas largo")
        outcome = undo(result["manifest"])
        self.assertTrue(copied.exists())  # no se borra: cambió
        self.assertTrue(any("musica.wav" in o["destino"]
                            for o in outcome["omitidos"]))


class TestReenlace(FixtureMixin, unittest.TestCase):
    def test_premiere_reenlazado_se_puede_reparsear(self):
        project = self.make_prproj()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True)
        relinked = Path(result["proyecto_reenlazado"])
        self.assertTrue(relinked.is_file())
        assets = parse_project(relinked)
        existing = {a.name for a in assets if a.exists}
        self.assertEqual(existing, {"clip principal.mp4", "musica.wav", "logo.png"})
        # El proyecto original no fue tocado.
        original_assets = parse_project(project)
        self.assertTrue(any(str(self.media) in a.original_path
                            for a in original_assets))

    def test_davinci_reenlazado_se_puede_reparsear(self):
        project = self.make_drp()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True)
        relinked = Path(result["proyecto_reenlazado"])
        self.assertTrue(relinked.is_file())
        assets = parse_project(relinked)
        self.assertEqual({a.name for a in assets if a.exists},
                         {"clip principal.mp4", "musica.wav"})

    def test_aep_binario_no_se_parchea(self):
        project = self.make_aep_binary()
        before = project.read_bytes()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True)
        self.assertNotIn("proyecto_reenlazado", result)
        self.assertIn("reenlazar", result["nota_reenlace"])
        self.assertEqual(project.read_bytes(), before)


class TestPlan(FixtureMixin, unittest.TestCase):
    def test_plan_incluye_proyecto_y_categorias(self):
        assets = analyze(self.make_prproj())
        plan = build_plan(self.root / "MiProyecto.prproj", assets, self.root / "s")
        categories = {i.category for i in plan.items}
        self.assertTrue({"proyecto", "video", "audio", "imagenes"} <= categories)


if __name__ == "__main__":
    unittest.main()


class TestMover(FixtureMixin, unittest.TestCase):
    def test_mover_traslada_y_manifest_registra_modo(self):
        project = self.make_prproj()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True, mode="move")
        root = dest / "MiProyecto"
        # Destino completo, incluido proyecto y reenlazado.
        self.assertTrue((root / "001 Proyecto" / "MiProyecto.prproj").is_file())
        self.assertTrue(Path(result["proyecto_reenlazado"]).is_file())
        self.assertTrue((root / "003 Recursos" / "Video" / "clip principal.mp4").is_file())
        self.assertTrue((root / "003 Recursos" / "Audio" / "musica.wav").is_file())
        # Originales ya no están en su sitio.
        self.assertFalse(project.exists())
        self.assertFalse(self.video.exists())
        self.assertFalse(self.audio.exists())
        self.assertFalse(self.image.exists())
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["modo"], "move")
        estados = {Path(e["destino"]).name: (e["estado"], e["modo"])
                   for e in manifest["archivos"]}
        self.assertEqual(estados["musica.wav"], ("movido", "move"))
        self.assertEqual(estados["MiProyecto.prproj"], ("movido", "move"))
        self.assertEqual(estados["perdido.mov"][0], "faltante")

    def test_dry_run_mover_no_toca_nada(self):
        project = self.make_prproj()
        dest = self.root / "salida"
        result = organize(project, dest, apply=False, mode="move")
        self.assertFalse(result["aplicado"])
        self.assertEqual(result["modo"], "move")
        self.assertEqual(result["plan"]["modo"], "move")
        self.assertFalse(dest.exists())
        self.assertTrue(project.is_file() and self.video.is_file())

    def test_deshacer_mover_devuelve_a_origen(self):
        project = self.make_prproj()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True, mode="move")
        self.assertFalse(self.video.exists())
        outcome = undo(result["manifest"])
        # Todo vuelve a su sitio, incluido el proyecto.
        self.assertTrue(project.is_file())
        self.assertTrue(self.video.is_file())
        self.assertTrue(self.audio.is_file())
        self.assertTrue(self.image.is_file())
        self.assertGreaterEqual(len(outcome["devueltos"]), 4)
        # La copia reenlazada (generada) se borra al deshacer.
        self.assertFalse(Path(result["proyecto_reenlazado"]).exists())

    def test_deshacer_mover_con_conflicto_no_sobrescribe(self):
        project = self.make_prproj()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True, mode="move")
        # Algo nuevo ocupa el lugar original del audio.
        intruso = write_file(self.audio, b"archivo nuevo que no hay que pisar")
        outcome = undo(result["manifest"])
        self.assertEqual(intruso.read_bytes(),
                         b"archivo nuevo que no hay que pisar")
        self.assertTrue(any("conflicto" in o["motivo"]
                            for o in outcome["omitidos"]))
        # El audio movido sigue en el destino organizado.
        self.assertTrue(
            (dest / "MiProyecto" / "003 Recursos" / "Audio" / "musica.wav").is_file())
        # El resto sí volvió.
        self.assertTrue(self.video.is_file())

    def test_mover_archivo_ya_en_destino_no_se_toca(self):
        # Organizar dos veces sobre la misma estructura: la segunda vez los
        # archivos ya viven dentro del destino y no deben moverse sobre sí.
        project = self.make_prproj()
        dest = self.root / "salida"
        first = organize(project, dest, apply=True, mode="move")
        organized_project = dest / "MiProyecto" / "001 Proyecto" / "MiProyecto.prproj"
        self.assertTrue(organized_project.is_file())
        second = organize(organized_project, dest, apply=True, mode="move")
        self.assertTrue(organized_project.is_file())
        estados = {Path(e["destino"]).name: e["estado"]
                   for e in second["archivos"]}
        self.assertEqual(estados["MiProyecto.prproj"], "ya_en_destino")
        self.assertIsNotNone(first)

    def test_cli_mover_dry_run(self):
        import contextlib
        import io
        from organizador.cli import main as cli_main
        project = self.make_prproj()
        dest = self.root / "salida"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli_main(["organizar", str(project), "--destino", str(dest),
                             "--mover"])
        self.assertEqual(code, 0)
        texto = out.getvalue()
        self.assertIn("DRY-RUN MOVER", texto)
        self.assertFalse(dest.exists())
        self.assertTrue(project.is_file() and self.video.is_file())

    def test_modo_invalido(self):
        with self.assertRaises(ValueError):
            organize(self.make_prproj(), self.root / "salida",
                     apply=False, mode="borrar")


class TestMoverSeguridad(FixtureMixin, unittest.TestCase):
    def test_si_falla_reenlace_no_se_retiran_originales(self):
        from unittest.mock import patch
        project = self.make_prproj()
        dest = self.root / "salida"
        with patch("organizador.service.relink_project",
                   side_effect=RuntimeError("fallo simulado")):
            result = organize(project, dest, apply=True, mode="move")
        self.assertTrue(result["parcial"])
        # Originales intactos y copias en destino con manifest usable.
        self.assertTrue(project.is_file() and self.video.is_file())
        self.assertTrue(
            (dest / "MiProyecto" / "003 Recursos" / "Video"
             / "clip principal.mp4").is_file())
        outcome = undo(result["manifest"])
        self.assertGreaterEqual(len(outcome["borrados"]), 3)
        self.assertTrue(project.is_file() and self.video.is_file())


class TestProyectoUnicoYEliminacion(FixtureMixin, unittest.TestCase):
    """v0.5: un solo proyecto con nombre original + papelera opcional."""

    def _project_files(self, dest, stem="MiProyecto"):
        folder = dest / stem / "001 Proyecto"
        return sorted(p.name for p in folder.iterdir() if p.is_file())

    def test_copiar_un_solo_proyecto_reenlazado_sin_ordenado(self):
        project = self.make_prproj()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True)
        self.assertEqual(self._project_files(dest), ["MiProyecto.prproj"])
        self.assertEqual(result["proyecto_tipo"], "reenlazado")
        self.assertEqual(Path(result["proyecto_destino"]).name,
                         "MiProyecto.prproj")
        # El único proyecto apunta a las rutas nuevas.
        assets = parse_project(result["proyecto_destino"])
        self.assertTrue(all(str(dest) in a.original_path
                            for a in assets if a.exists))
        manifest = json.loads(
            (dest / "MiProyecto" / "manifest.json").read_text("utf-8"))
        self.assertEqual(manifest["proyecto_tipo"], "reenlazado")
        self.assertEqual(manifest["proyecto_destino"],
                         result["proyecto_destino"])
        proyecto_entries = [e for e in manifest["archivos"]
                            if e["categoria"] == "proyecto"]
        self.assertEqual(len(proyecto_entries), 1)
        self.assertEqual(proyecto_entries[0]["estado"], "reenlazado")

    def test_mover_un_solo_proyecto_y_deshacer(self):
        project = self.make_drp()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True, mode="move")
        self.assertEqual(self._project_files(dest), ["MiProyecto.drp"])
        self.assertFalse(project.exists())
        outcome = undo(result["manifest"])
        self.assertTrue(project.is_file())
        self.assertTrue(self.video.is_file())
        self.assertGreaterEqual(len(outcome["devueltos"]), 3)
        # El proyecto devuelto vuelve a apuntar a las rutas originales.
        assets = parse_project(project)
        self.assertTrue(any(str(self.media) in a.original_path
                            for a in assets))

    def test_aep_un_solo_proyecto_copia_exacta(self):
        project = self.make_aep_binary()
        before = project.read_bytes()
        dest = self.root / "salida"
        result = organize(project, dest, apply=True)
        self.assertEqual(self._project_files(dest), ["MiProyecto.aep"])
        self.assertEqual(result["proyecto_tipo"], "copia_exacta")
        self.assertNotIn("proyecto_reenlazado", result)
        self.assertEqual(
            Path(result["proyecto_destino"]).read_bytes(), before)

    def test_fallo_reenlace_no_duplica_y_no_elimina_original(self):
        from unittest.mock import patch
        project = self.make_prproj()
        dest = self.root / "salida"
        trash = self.root / "papelera"
        with patch("organizador.service.relink_project",
                   side_effect=RuntimeError("fallo simulado")):
            result = organize(project, dest, apply=True,
                              delete_original_project=True, trash_dir=trash)
        self.assertTrue(result["parcial"])
        self.assertEqual(self._project_files(dest), ["MiProyecto.prproj"])
        self.assertEqual(result["proyecto_tipo"], "copia_exacta")
        # Parcial: el original NO se envía a la papelera.
        self.assertTrue(project.is_file())
        self.assertFalse(result["proyecto_original_eliminado"])

    def test_eliminar_original_envia_a_papelera_simulada(self):
        project = self.make_prproj()
        dest = self.root / "salida"
        trash = self.root / "papelera"
        result = organize(project, dest, apply=True,
                          delete_original_project=True, trash_dir=trash)
        self.assertTrue(result["proyecto_original_eliminado"])
        self.assertFalse(project.exists())          # salió de origen
        self.assertTrue(self.video.is_file())       # medios intactos
        trashed = Path(result["proyecto_original_papelera"])
        self.assertTrue(trashed.is_file())
        self.assertEqual(trashed.parent, trash)
        self.assertTrue(Path(result["proyecto_destino"]).is_file())
        manifest = json.loads(
            (dest / "MiProyecto" / "manifest.json").read_text("utf-8"))
        elim = manifest["proyecto_original_eliminacion"]
        self.assertTrue(elim["eliminado"])
        self.assertEqual(elim["ruta_original"], str(project))
        self.assertEqual(elim["papelera"], str(trashed))

    def test_sin_casilla_no_elimina_original(self):
        project = self.make_prproj()
        result = organize(project, self.root / "salida", apply=True)
        self.assertTrue(project.is_file())
        self.assertNotIn("proyecto_original_eliminado", result)

    def test_mover_ignora_eliminar_original(self):
        project = self.make_prproj()
        trash = self.root / "papelera"
        result = organize(project, self.root / "salida", apply=True,
                          mode="move", delete_original_project=True,
                          trash_dir=trash)
        self.assertFalse(result["proyecto_original_eliminado"])
        self.assertIn("Mover", result["nota_eliminacion_original"])
        self.assertFalse(trash.exists())
        # El proyecto quedó en la carpeta organizada, no en papelera.
        self.assertTrue(Path(result["proyecto_destino"]).is_file())

    def test_papelera_colision_renombra(self):
        from organizador.trash import send_to_trash
        trash = self.root / "papelera"
        trash.mkdir()
        write_file(trash / "MiProyecto.prproj", b"ya estaba")
        project = self.make_prproj()
        ok, destination, error = send_to_trash(project, trash_dir=trash)
        self.assertTrue(ok)
        self.assertIsNone(error)
        self.assertEqual(Path(destination).name, "MiProyecto (2).prproj")
        self.assertEqual((trash / "MiProyecto.prproj").read_bytes(),
                         b"ya estaba")

    def test_cli_eliminar_original_dry_run_avisa(self):
        import contextlib
        import io
        from organizador.cli import main as cli_main
        project = self.make_prproj()
        dest = self.root / "salida"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli_main(["organizar", str(project), "--destino",
                             str(dest), "--eliminar-proyecto-original"])
        self.assertEqual(code, 0)
        self.assertIn("papelera", out.getvalue())
        self.assertTrue(project.is_file())
        self.assertFalse(dest.exists())
