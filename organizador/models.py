"""Modelo común de datos para todos los parsers."""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

CATEGORY_EXTENSIONS: dict[str, set[str]] = {
    "video": {"mp4", "mov", "mkv", "avi", "mxf", "m4v", "webm", "r3d", "braw", "mpg", "mpeg", "wmv"},
    "audio": {"wav", "mp3", "aac", "flac", "aiff", "aif", "ogg", "m4a", "wma"},
    "imagenes": {"jpg", "jpeg", "png", "gif", "webp", "tiff", "tif", "bmp", "heic", "exr", "dng"},
    "graficos": {"psd", "ai", "svg", "eps", "indd"},
    "fx": {"ffx", "mogrt", "ofx", "prfpset", "aep", "drfx", "setting"},
    "fuentes_luts": {"ttf", "otf", "woff", "woff2", "cube", "lut", "3dl"},
    "entregables": set(),
}

MEDIA_EXTENSIONS: set[str] = set().union(*CATEGORY_EXTENSIONS.values())

# Carpeta destino (relativa a la raíz del proyecto organizado) por categoría.
CATEGORY_FOLDERS: dict[str, str] = {
    "video": "003 Recursos/Video",
    "audio": "003 Recursos/Audio",
    "imagenes": "003 Recursos/Imagenes",
    "graficos": "003 Recursos/Graficos",
    "fx": "004 FX",
    "fuentes_luts": "005 Fuentes_y_LUTs",
    "entregables": "002 Entregables",
    "otros": "003 Recursos/Otros",
    "proyecto": "001 Proyecto",
}

_DELIVERABLE_HINTS = ("export", "entregable", "final", "render", "master", "salida")


def categorize(filename: str) -> str:
    """Clasifica un archivo por extensión (y pistas de entregable en el nombre)."""
    path = Path(filename)
    ext = path.suffix.lower().lstrip(".")
    stem = path.stem.lower()
    if ext in CATEGORY_EXTENSIONS["video"] and any(h in stem for h in _DELIVERABLE_HINTS):
        return "entregables"
    for category, exts in CATEGORY_EXTENSIONS.items():
        if ext in exts:
            return category
    return "otros"


def _basename(raw_path: str) -> str:
    # Funciona con rutas de Windows (\) y Unix (/) sin importar el SO actual.
    return raw_path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]


@dataclass
class AssetReference:
    """Un archivo referenciado por un proyecto de edición."""

    original_path: str
    source: str = "desconocido"          # ej. "premiere-xml", "davinci-scan", "ae-binario"
    confidence: float = 0.5               # 0..1, qué tan segura es la detección
    project_dir: str = ""                 # carpeta del proyecto (para rutas relativas)
    found_path: str | None = None         # ruta localizada por el scanner
    candidates: list[str] = field(default_factory=list)  # duplicados ambiguos
    status: str = "sin_revisar"           # encontrado|localizado|faltante|ambiguo

    @property
    def name(self) -> str:
        return _basename(self.original_path)

    @property
    def extension(self) -> str:
        return Path(self.name).suffix.lower().lstrip(".")

    @property
    def category(self) -> str:
        return categorize(self.name)

    @property
    def resolved_original(self) -> Path:
        p = Path(self.original_path)
        if not p.is_absolute() and self.project_dir:
            return Path(self.project_dir) / p
        return p

    @property
    def exists(self) -> bool:
        return self.resolved_original.is_file()

    @property
    def size(self) -> int | None:
        for candidate in (self.found_path, str(self.resolved_original)):
            if candidate and os.path.isfile(candidate):
                return os.path.getsize(candidate)
        return None

    @property
    def source_path(self) -> str | None:
        """Ruta real desde la que se puede copiar, o None si no se localizó."""
        if self.found_path and os.path.isfile(self.found_path):
            return self.found_path
        if self.exists:
            return str(self.resolved_original)
        return None

    def refresh_status(self) -> None:
        if self.found_path:
            self.status = "localizado"
        elif self.exists:
            self.status = "encontrado"
        elif self.candidates:
            self.status = "ambiguo"
        else:
            self.status = "faltante"

    def to_dict(self) -> dict:
        data = asdict(self)
        data.update(
            name=self.name,
            extension=self.extension,
            category=self.category,
            exists=self.exists,
            size=self.size,
            source_path=self.source_path,
        )
        return data


def dedupe(assets: list[AssetReference]) -> list[AssetReference]:
    """Deduplica por ruta normalizada conservando la mayor confianza."""
    best: dict[str, AssetReference] = {}
    for asset in assets:
        key = asset.original_path.replace("\\", "/").lower()
        current = best.get(key)
        if current is None or asset.confidence > current.confidence:
            best[key] = asset
    result = sorted(best.values(), key=lambda a: (a.category, a.name.lower()))
    for asset in result:
        asset.refresh_status()
    return result
