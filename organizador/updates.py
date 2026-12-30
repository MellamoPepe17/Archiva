"""Consulta opcional de versiones estables. El instalador lo abre el usuario."""
import json
import re
from . import __version__

REPOSITORY = ""  # CI escribe propietario/repositorio antes de compilar


def newer(tag):
    return bool(re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag) and
                tuple(map(int, tag[1:].split("."))) >
                tuple(map(int, __version__.split("."))))


def check(window, manual=True):
    from PySide6.QtCore import QUrl
    from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
    from PySide6.QtWidgets import QMessageBox
    from PySide6.QtGui import QDesktopServices
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", REPOSITORY):
        if manual:
            QMessageBox.information(window, "Archiva " + __version__,
                                    "Esta compilación local aún no tiene un repositorio de versiones.")
        return
    if getattr(window, "_checking", False):
        return
    window._checking = True
    manager = QNetworkAccessManager(window)
    request = QNetworkRequest(QUrl(f"https://api.github.com/repos/{REPOSITORY}/releases/latest"))
    request.setTransferTimeout(9000)
    reply = manager.get(request)

    def complete():
        window._checking = False
        try:
            tag = json.loads(bytes(reply.readAll()))["tag_name"]
            if not isinstance(tag, str) or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
                raise ValueError()
        except (ValueError, TypeError, KeyError):
            if manual:
                QMessageBox.warning(window, "Actualizaciones",
                                    "No se pudo consultar GitHub. Revisa tu conexión o intenta más tarde.")
            return
        finally:
            manager.deleteLater()
        if newer(tag) and not window._busy:
            if QMessageBox.question(window, "Nueva versión",
                                    f"Archiva {tag} está disponible. ¿Abrir la página de descarga?") == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl(f"https://github.com/{REPOSITORY}/releases/tag/{tag}"))
        elif manual and not newer(tag):
            QMessageBox.information(window, "Archiva", "Tienes la versión más reciente.")
    reply.finished.connect(complete)
