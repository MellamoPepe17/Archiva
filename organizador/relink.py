"""Reenlazado: deja UN solo proyecto en destino, con su nombre original.

El archivo destino (la copia exacta ya recopilada en 001 Proyecto) se
sustituye atómicamente por la versión reenlazada a las rutas nuevas:
nunca coexisten "nombre.ext" y "nombre_ordenado.ext", y si el reenlace
falla a mitad, la copia exacta queda intacta. Nunca se modifica el
proyecto original de origen. After Effects .aep binario no se parchea.
"""
from __future__ import annotations

from . import drp
import html
import gzip
import os
import tempfile
import zipfile
from pathlib import Path


def _path_variants(path: str) -> list[str]:
    variants = {path, path.replace("\\", "/"), path.replace("/", "\\")}
    return sorted(variants, key=len, reverse=True)


def _replace_paths(text: str, mapping: dict[str, str]) -> str:
    # Reemplaza primero las rutas más largas para evitar reemplazos parciales.
    for original in sorted(mapping, key=len, reverse=True):
        for variant in _path_variants(original):
            if variant in text:
                text = text.replace(variant, mapping[original])
    return text


def relink_premiere(project_path: Path, mapping: dict[str, str],
                    destination: Path) -> Path:
    raw = project_path.read_bytes()
    try:
        text = gzip.decompress(raw).decode("utf-8", errors="ignore")
    except (OSError, EOFError):
        text = raw.decode("utf-8", errors="ignore")
    new_text = _replace_paths(text, mapping)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(gzip.compress(new_text.encode("utf-8")))
    return destination


def relink_davinci(project_path: Path, mapping: dict[str, str],
                   destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    pool = drp.pool_paths(project_path)
    targets = {k: str(Path(v).absolute()) for k,v in mapping.items()}
    expected = [targets.get(p, p) for p in pool]
    with zipfile.ZipFile(project_path) as source, zipfile.ZipFile(destination, "w") as target:
        target.comment = source.comment
        for info in source.infolist():
            data = source.read(info)
            if drp.pool_member(info.filename):
                data = drp.rewrite_pool(data, targets)
            if info.filename.lower().endswith((".xml", ".drt", ".txt")):
                visible = [html.unescape(m[2].decode("utf8")) for m in drp.PATH.finditer(data)]
                aliases = drp.aliases(pool, visible)
                combined = dict(targets)
                for old, canonical in aliases.items():
                    if canonical in targets:
                        combined.setdefault(old, targets[canonical])
                data = drp.rewrite_paths(data, combined)
            target.writestr(info, data)
    if drp.pool_paths(destination) != expected:
        raise ValueError("La comprobación del Media Pool falló.")
    return destination


def relink_aepx(project_path: Path, mapping: dict[str, str],
                destination: Path) -> Path:
    text = project_path.read_bytes().decode("utf-8", errors="ignore")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(_replace_paths(text, mapping), encoding="utf-8")
    return destination


def relink_project(project_path: str | Path, mapping: dict[str, str],
                   destination_dir: str | Path,
                   destination_path: str | Path | None = None
                   ) -> tuple[Path | None, str]:
    """Reenlaza dejando un único proyecto con su nombre original.

    Escribe primero en un temporal junto al destino y sustituye con
    os.replace (atómico): si algo falla, la copia exacta previa en
    `destination_path` queda intacta. Devuelve (ruta destino o None, nota).
    """
    project_path = Path(project_path)
    ext = project_path.suffix.lower()
    destination = (Path(destination_path) if destination_path
                   else Path(destination_dir) / project_path.name)
    writers = {
        ".prproj": (relink_premiere, "Premiere"),
        ".drp": (relink_davinci, "DaVinci"),
        ".aepx": (relink_aepx, "After Effects (.aepx)"),
    }
    if ext == ".aep":
        return None, (
            "After Effects (.aep): no se parchea el binario. Queda un solo "
            "proyecto con su nombre original en 001 Proyecto (copia exacta) "
            "y los archivos recopilados en la carpeta raíz; al abrirlo, "
            "After Effects pedirá reenlazar y podrá encontrar el resto "
            "dentro de esa carpeta.")
    if ext not in writers:
        return None, (f"Formato {ext} sin reenlazado automático; queda la "
                      f"copia exacta con su nombre original en 001 Proyecto.")
    writer, editor = writers[ext]
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=destination.parent, prefix=".reenlace-", suffix=ext)
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        writer(project_path, mapping, tmp)
        if not tmp.is_file() or tmp.stat().st_size == 0:
            raise OSError("el proyecto reenlazado quedó vacío")
        if ext == ".drp":
            refs = drp.pool_paths(tmp)
            if refs:
                verified = sum(Path(p).is_file() for p in refs)
                note = f"DaVinci Resolve · {verified} de {len(refs)} referencias del Media Pool con archivo disponible."
        os.replace(tmp, destination)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    if ext == ".drp" and refs:
        return destination, note
    return destination, (
        f"Proyecto {editor} reenlazado: es el único archivo de proyecto "
        f"en 001 Proyecto, con su nombre original ({destination.name}).")
