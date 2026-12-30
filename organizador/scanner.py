"""Scanner: localiza archivos faltantes en carpetas autorizadas por el usuario."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Iterable

from .models import AssetReference

_IGNORED_DIRS = {
    ".cache", "cache", "caches", "__pycache__", ".trash", "$recycle.bin",
    "system volume information", ".spotlight-v100", ".fseventsd",
    "media cache", "media cache files", "peak files", "proxy", "proxies",
}


def build_index(folders: Iterable[str | Path],
                progress: Callable[[str], None] | None = None,
                cancelled: Callable[[], bool] | None = None,
                wanted: set[str] | None = None) -> dict[str, list[Path]]:
    """Indexa archivos por nombre (minúsculas) en las carpetas autorizadas."""
    index: dict[str, list[Path]] = {}
    seen = set()
    for folder in folders:
        root = Path(folder).expanduser()
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            if cancelled and cancelled():
                return index
            if dirpath in seen:
                dirnames.clear()
                continue
            seen.add(dirpath)
            dirnames[:] = [d for d in dirnames if d.lower() not in _IGNORED_DIRS]
            if progress:
                progress(dirpath)
            for i, filename in enumerate(filenames):
                if i % 256 == 0 and cancelled and cancelled():
                    return index
                if wanted is not None and filename.lower() not in wanted:
                    continue
                index.setdefault(filename.lower(), []).append(Path(dirpath) / filename)
    return index


def locate_missing(assets: list[AssetReference],
                   folders: Iterable[str | Path],
                   progress: Callable[[str], None] | None = None,
                   cancelled: Callable[[], bool] | None = None) -> list[AssetReference]:
    """Busca los archivos que no existen en su ruta original.

    - Un solo candidato -> localizado.
    - Varios candidatos -> se desambigua por tamaño si el tamaño original
      se conoce y coincide con uno solo; si no, queda marcado ambiguo.
    """
    missing = [a for a in assets if not a.exists and not a.found_path and not a.candidates]
    if missing and folders:
        index = build_index(folders, progress=progress, cancelled=cancelled,
                            wanted={a.name.lower() for a in missing})
        for asset in missing:
            candidates = index.get(asset.name.lower(), [])
            if len(candidates) == 1:
                asset.found_path = str(candidates[0])
            elif len(candidates) > 1:
                known_size = asset.size  # None si el original no existe
                by_size = [c for c in candidates
                           if known_size is not None and c.stat().st_size == known_size]
                if len(by_size) == 1:
                    asset.found_path = str(by_size[0])
                else:
                    asset.candidates = [str(c) for c in candidates]
    for asset in assets:
        asset.refresh_status()
    return assets
