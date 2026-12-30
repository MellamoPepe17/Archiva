"""Parsers de proyectos: Premiere .prproj, DaVinci .drp, After Effects .aep/.aepx.

Todos devuelven list[AssetReference]. Ningún parser modifica el archivo original.
"""
from __future__ import annotations

import gzip
import html
import re
import zipfile
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from . import drp
from .models import MEDIA_EXTENSIONS, AssetReference, dedupe

_EXT_PATTERN = "|".join(sorted(MEDIA_EXTENSIONS, key=len, reverse=True))

# Rutas absolutas Unix (/Users/...) o Windows (C:\... o C:/...) terminadas en
# una extensión de medios conocida. Permite espacios dentro de la ruta.
_ABS_PATH_RE = re.compile(
    r"(?:[A-Za-z]:[\\/]|/)(?:[^<>\"'\r\n\t]+?)\.(?:" + _EXT_PATTERN + r")\b",
    re.IGNORECASE,
)


def _clean(raw: str) -> str:
    text = html.unescape(raw).strip().strip('"').strip("'")
    if text.lower().startswith("file://"):
        text = unquote(text[7:])
        # file:///C:/... -> C:/...
        if re.match(r"^/[A-Za-z]:", text):
            text = text[1:]
    return text


def _is_media_path(text: str) -> bool:
    ext = Path(text.replace("\\", "/")).suffix.lower().lstrip(".")
    return ext in MEDIA_EXTENSIONS


def _extract_from_xml_text(text: str, source: str, project_dir: str,
                           confidence: float = 0.95) -> list[AssetReference]:
    """Extrae rutas de valores XML (texto y atributos) y por escaneo de respaldo."""
    assets: list[AssetReference] = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        root = None
    if root is not None:
        for element in root.iter():
            values = list(element.attrib.values())
            if element.text:
                values.append(element.text)
            for value in values:
                value = _clean(value)
                if value and _is_media_path(value) and ("/" in value or "\\" in value):
                    assets.append(AssetReference(
                        original_path=value, source=source,
                        confidence=confidence, project_dir=project_dir))
    assets.extend(_scan_paths(text, source + "-scan", project_dir,
                              confidence=min(confidence, 0.7)))
    return assets


def _scan_paths(text: str, source: str, project_dir: str,
                confidence: float = 0.6) -> list[AssetReference]:
    assets = []
    for match in _ABS_PATH_RE.finditer(text):
        value = _clean(match.group(0))
        # Recorta basura típica que el escaneo puede arrastrar al inicio.
        value = value.lstrip("=(:,;")
        if _is_media_path(value):
            assets.append(AssetReference(
                original_path=value, source=source,
                confidence=confidence, project_dir=project_dir))
    return assets


def parse_premiere(path: Path) -> list[AssetReference]:
    """Premiere .prproj = XML comprimido con gzip."""
    raw = path.read_bytes()
    try:
        text = gzip.decompress(raw).decode("utf-8", errors="ignore")
    except (OSError, EOFError):
        text = raw.decode("utf-8", errors="ignore")  # por si viene sin comprimir
    return dedupe(_extract_from_xml_text(text, "premiere-xml", str(path.parent)))


def parse_davinci(path: Path) -> list[AssetReference]:
    """DaVinci .drp = ZIP con XML del proyecto dentro."""
    assets: list[AssetReference] = []
    project_dir = str(path.parent)
    pool = []
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                try:
                    data = archive.read(info)
                except (KeyError, RuntimeError, zipfile.BadZipFile):
                    raise ValueError("No se pudo leer el archivo de DaVinci.")
                if drp.pool_member(info.filename):
                    pool.extend(drp.paths(data))
                text = data.decode("utf-8", errors="ignore")
                if info.filename.lower().endswith((".xml", ".drt", ".txt")):
                    assets.extend(_extract_from_xml_text(
                        text, "davinci-xml", project_dir))
                else:
                    assets.extend(_scan_paths(text, "davinci-scan", project_dir))
    else:
        # Respaldo: tratarlo como texto/binario y escanear rutas.
        text = path.read_bytes().decode("utf-8", errors="ignore")
        assets.extend(_scan_paths(text, "davinci-scan", project_dir))
    if pool:
        assets = dedupe(assets)
        visible = drp.aliases(pool, [a.original_path for a in assets])
        by_path = {p: AssetReference(p, "davinci-pool", 1.0, project_dir)
                   for p in pool if _is_media_path(p)}
        for a in assets:
            link = by_path.get(visible.get(a.original_path))
            if link is None:
                by_path.setdefault(a.original_path, a)
            elif not link.exists and a.exists:
                if link.found_path and link.found_path != a.original_path:
                    link.candidates = [link.found_path, a.original_path]
                    link.found_path = None
                elif not link.candidates:
                    link.found_path = a.original_path
        assets = list(by_path.values())
        for a in assets:
            a.refresh_status()
        return sorted(assets, key=lambda a: (a.category, a.name.lower()))
    return dedupe(assets)


def parse_after_effects_xml(path: Path) -> list[AssetReference]:
    """.aepx = XML."""
    text = path.read_bytes().decode("utf-8", errors="ignore")
    return dedupe(_extract_from_xml_text(text, "ae-xml", str(path.parent)))


def parse_after_effects_binary(path: Path) -> list[AssetReference]:
    """.aep binario: extracción de rutas en UTF-8 y UTF-16LE/BE.

    Es una heurística: la confianza es menor que en los formatos XML y
    puede haber falsos positivos o rutas no detectadas.
    """
    data = path.read_bytes()
    assets: list[AssetReference] = []
    for encoding in ("utf-8", "utf-16-le", "utf-16-be"):
        text = data.decode(encoding, errors="ignore")
        assets.extend(_scan_paths(text, f"ae-binario-{encoding}",
                                  str(path.parent), confidence=0.55))
    return dedupe(assets)


_PARSERS = {
    ".prproj": parse_premiere,
    ".drp": parse_davinci,
    ".aepx": parse_after_effects_xml,
    ".aep": parse_after_effects_binary,
}

SUPPORTED_EXTENSIONS = sorted(_PARSERS)


def editor_name(path: str | Path) -> str:
    ext = Path(path).suffix.lower()
    return {
        ".prproj": "Premiere Pro",
        ".drp": "DaVinci Resolve",
        ".aep": "After Effects",
        ".aepx": "After Effects",
    }.get(ext, "Desconocido")


def parse_project(path: str | Path) -> list[AssetReference]:
    path = Path(path)
    parser = _PARSERS.get(path.suffix.lower())
    if parser is None:
        raise ValueError(
            f"Formato no soportado: {path.suffix}. "
            f"Soportados: {', '.join(SUPPORTED_EXTENSIONS)}")
    if not path.is_file():
        raise FileNotFoundError(f"No existe el proyecto: {path}")
    return parser(path)
