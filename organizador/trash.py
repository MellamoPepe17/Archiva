"""Enviar archivos a la papelera del sistema (nunca borrado permanente).

- macOS: ~/.Trash (renombrando si colisiona).
- Windows: API del sistema SHFileOperationW con FOF_ALLOWUNDO.
- Linux: papelera XDG (~/.local/share/Trash con su .trashinfo).
Si la papelera no está disponible se reporta el error y NO se borra
permanentemente en silencio.
"""
from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime
from pathlib import Path


def _unique_in(folder: Path, name: str) -> Path:
    candidate = folder / name
    counter = 2
    stem, suffix = Path(name).stem, Path(name).suffix
    while candidate.exists():
        candidate = folder / f"{stem} ({counter}){suffix}"
        counter += 1
    return candidate


def _move_to_trash_dir(path: Path, trash_dir: Path) -> Path:
    trash_dir.mkdir(parents=True, exist_ok=True)
    destination = _unique_in(trash_dir, path.name)
    shutil.move(str(path), str(destination))
    return destination


def _windows_recycle(path: Path) -> None:
    """Papelera de Windows vía SHFileOperationW (sin dependencias)."""
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", wintypes.WORD),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", wintypes.LPVOID),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE = 0x0003
    FOF_ALLOWUNDO = 0x0040
    FOF_NOCONFIRMATION = 0x0010
    FOF_SILENT = 0x0004
    op = SHFILEOPSTRUCTW()
    op.wFunc = FO_DELETE
    # pFrom debe terminar en doble nulo.
    op.pFrom = str(path.resolve()) + "\x00"
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if result != 0 or op.fAnyOperationsAborted:
        raise OSError(f"SHFileOperationW devolvió {result}")


def send_to_trash(path: str | Path,
                  trash_dir: str | Path | None = None
                  ) -> tuple[bool, str | None, str | None]:
    """Envía `path` a la papelera. Devuelve (ok, destino, error).

    `trash_dir` inyectable para pruebas (nunca tocar la papelera real).
    """
    path = Path(path)
    if not path.is_file():
        return False, None, f"El archivo ya no existe: {path}"
    try:
        if trash_dir is not None:
            destination = _move_to_trash_dir(path, Path(trash_dir))
            return True, str(destination), None
        if sys.platform == "darwin":
            destination = _move_to_trash_dir(path, Path.home() / ".Trash")
            return True, str(destination), None
        if sys.platform.startswith("win"):
            _windows_recycle(path)
            return True, "Papelera de reciclaje de Windows", None
        # Linux / XDG Trash.
        data_home = Path(os.environ.get(
            "XDG_DATA_HOME", Path.home() / ".local" / "share"))
        files_dir = data_home / "Trash" / "files"
        info_dir = data_home / "Trash" / "info"
        destination = _move_to_trash_dir(path, files_dir)
        info_dir.mkdir(parents=True, exist_ok=True)
        info = info_dir / (destination.name + ".trashinfo")
        info.write_text(
            "[Trash Info]\n"
            f"Path={path.resolve()}\n"
            f"DeletionDate={datetime.now().isoformat(timespec='seconds')}\n",
            encoding="utf-8")
        return True, str(destination), None
    except OSError as error:
        return False, None, f"No se pudo enviar a la papelera: {error}"
