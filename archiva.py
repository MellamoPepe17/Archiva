"""Lanzador principal de Archiva (también entrada para PyInstaller).

Uso:
  python archiva.py            -> abre la interfaz gráfica
  python archiva.py analizar ... -> CLI

La GUI usa PySide6 (pip install -r requirements.txt). Si PySide6 no
está instalado, cae a la GUI Tkinter clásica con un aviso claro.
"""
import sys

from pathlib import Path
import traceback


def gui_arguments(args, frozen=False):
    """Los eventos de Finder no son comandos de la CLI."""
    if frozen and sys.platform == "darwin":
        if args and args[0] in ("analizar", "organizar", "deshacer", "--version", "--help"):
            return None
        return ["--smoke-test"] if args == ["--smoke-test"] else []
    return args if args in ([], ["--smoke-test"]) else None


def report_start_error():
    log = Path.home() / "archiva-errores.log"
    try:
        with log.open("a", encoding="utf-8") as output:
            traceback.print_exc(file=output)
        explanation = f"Consulta el registro de inicio en {log}."
    except OSError:
        explanation = "No se pudo escribir el registro de inicio."
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, explanation, "Archiva no pudo iniciar", 0x10)
    if sys.platform == "darwin":
        try:
            from AppKit import NSAlert, NSApplication
            NSApplication.sharedApplication()
            alert = NSAlert.alloc().init()
            alert.setMessageText_("Archiva no pudo abrir la ventana")
            alert.setInformativeText_(explanation)
            alert.runModal()
        except Exception:
            pass



def main() -> int:
    args = gui_arguments(sys.argv[1:], getattr(sys, "frozen", False))
    if args is None:
        from organizador.cli import main as cli_main
        return cli_main(sys.argv[1:])
    try:
        from organizador.gui_qt import main as gui_main
    except ImportError:
        if getattr(sys, "frozen", False):
            raise
        print("Aviso: PySide6 no está instalado; abriendo la interfaz "
              "clásica (Tkinter).\nPara la interfaz nueva ejecuta: "
              "pip install -r requirements.txt", file=sys.stderr)
        from organizador.gui import main as gui_main
    return gui_main([sys.argv[0], *args])


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        if not getattr(sys, "frozen", False):
            raise
        report_start_error()
        raise SystemExit(1)
