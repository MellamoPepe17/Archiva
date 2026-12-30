"""Configuración persistente de Archiva (QSettings).

Todos los ajustes de la pantalla de configuración viven aquí, con
valores por defecto seguros. Se guardan automáticamente al cambiarlos
(sin botón Guardar) y se cargan al arrancar.

Persistencia: QSettings con organización/aplicación "Archiva" (en Mac
queda en ~/Library/Preferences, en Windows en el registro). Para
pruebas se puede inyectar una ruta de archivo .ini, o definir la
variable de entorno ARCHIVA_SETTINGS_FILE con esa ruta.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from PySide6.QtCore import QSettings

ENV_SETTINGS_FILE = "ARCHIVA_SETTINGS_FILE"

WINDOW_MODES = ("glass", "opaque")
DEFAULT_MODES = ("copy", "move")
AMBIGUOUS_MODES = ("skip", "ask")

# Opacidad del cristal por defecto (%). El velo aplicado tiene un
# mínimo legible aunque el slider esté en 0 (ver gui_qt).
DEFAULT_GLASS_OPACITY = 45
DEFAULT_LIGHT_INTENSITY = 100      # % (0..150)


def default_search_folders() -> list[str]:
    if os.name == "nt":
        from PySide6.QtCore import QStandardPaths
        locations = QStandardPaths.StandardLocation
        folders = [QStandardPaths.writableLocation(loc) for loc in
                   (locations.DesktopLocation, locations.DownloadLocation)]
        if all(folders):
            return list(dict.fromkeys(folders))
    # Con ~ tal como se muestran en la interfaz; el scanner y el
    # organizador expanden la ruta al usarla.
    return ["~/Desktop", "~/Downloads"]


@dataclass
class AppSettings:
    """Ajustes de la pantalla de configuración, ya validados."""

    window_mode: str = "glass"            # glass | opaque
    glass_opacity: int = DEFAULT_GLASS_OPACITY   # 0..100
    light_intensity: int = DEFAULT_LIGHT_INTENSITY  # 0..150
    default_mode: str = "copy"            # copy | move (solo al arrancar)
    search_folders: list[str] = field(default_factory=default_search_folders)
    destination: str = ""
    ambiguous_mode: str = "skip"          # skip | ask
    confirm_move: bool = True
    confirm_trash: bool = True
    reduce_animations: bool = False
    glass_blur: int = 40
    accent: str = "#ff8a3d"

    def validated(self) -> "AppSettings":
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(self.accent)):
            self.accent = "#ff8a3d"
        if self.window_mode not in WINDOW_MODES:
            self.window_mode = "glass"
        self.glass_blur = max(0, min(100, int(self.glass_blur)))
        self.glass_opacity = max(0, min(100, int(self.glass_opacity)))
        self.light_intensity = max(0, min(150, int(self.light_intensity)))
        if self.default_mode not in DEFAULT_MODES:
            self.default_mode = "copy"
        if self.ambiguous_mode not in AMBIGUOUS_MODES:
            self.ambiguous_mode = "skip"
        folders: list[str] = []
        for folder in self.search_folders or []:
            folder = str(folder).strip()
            if folder and folder not in folders:
                folders.append(folder)
        self.search_folders = folders
        self.destination = str(self.destination or "")
        self.confirm_move = bool(self.confirm_move)
        self.confirm_trash = bool(self.confirm_trash)
        self.reduce_animations = bool(self.reduce_animations)
        return self


def _as_bool(value, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on", "sí", "si")


def _as_list(value) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    text = str(value).strip()
    return [text] if text else []


class SettingsStore:
    """Lee/escribe AppSettings en QSettings (inyectable para pruebas)."""

    def __init__(self, path: str | Path | None = None):
        if path is None:
            path = os.environ.get(ENV_SETTINGS_FILE) or None
        if path:
            self._settings = QSettings(str(path), QSettings.Format.IniFormat)
        else:
            self._settings = QSettings("Archiva", "Archiva")

    @property
    def qsettings(self) -> QSettings:
        return self._settings

    def load(self) -> AppSettings:
        s = self._settings
        defaults = AppSettings()
        folders = _as_list(s.value("organizacion/carpetas_busqueda"))
        settings = AppSettings(
            accent=str(s.value("apariencia/acento", defaults.accent)),
            window_mode=str(s.value("apariencia/modo_ventana",
                                    defaults.window_mode)),
            glass_blur=int(s.value("apariencia/difuminado", defaults.glass_blur)),
            glass_opacity=int(s.value("apariencia/opacidad_cristal",
                                      defaults.glass_opacity)),
            light_intensity=int(s.value("apariencia/intensidad_luz",
                                        defaults.light_intensity)),
            default_mode=str(s.value("organizacion/modo_defecto",
                                     defaults.default_mode)),
            search_folders=(folders if folders is not None
                            else defaults.search_folders),
            destination=str(s.value("organizacion/destino",
                                    defaults.destination) or ""),
            ambiguous_mode=str(s.value("organizacion/ambiguos",
                                       defaults.ambiguous_mode)),
            confirm_move=_as_bool(
                s.value("seguridad/confirmar_mover"), True),
            confirm_trash=_as_bool(
                s.value("seguridad/confirmar_papelera"), True),
            reduce_animations=_as_bool(
                s.value("rendimiento/reducir_animaciones"), False),
        )
        return settings.validated()

    def save(self, settings: AppSettings) -> None:
        settings.validated()
        s = self._settings
        s.setValue("apariencia/acento", settings.accent)
        s.setValue("apariencia/modo_ventana", settings.window_mode)
        s.setValue("apariencia/difuminado", settings.glass_blur)
        s.setValue("apariencia/opacidad_cristal", settings.glass_opacity)
        s.setValue("apariencia/intensidad_luz", settings.light_intensity)
        s.setValue("organizacion/modo_defecto", settings.default_mode)
        s.setValue("organizacion/carpetas_busqueda",
                   list(settings.search_folders))
        s.setValue("organizacion/destino", settings.destination)
        s.setValue("organizacion/ambiguos", settings.ambiguous_mode)
        s.setValue("seguridad/confirmar_mover", settings.confirm_move)
        s.setValue("seguridad/confirmar_papelera", settings.confirm_trash)
        s.setValue("rendimiento/reducir_animaciones",
                   settings.reduce_animations)
        s.sync()

    def reset(self) -> AppSettings:
        """Vuelve a valores por defecto y los persiste."""
        self._settings.clear()
        defaults = AppSettings()
        self.save(defaults)
        return defaults
