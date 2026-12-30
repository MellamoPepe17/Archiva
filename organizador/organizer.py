"""Organizador seguro: planifica, copia o mueve, y deshace.

Seguridad ante todo:
- Modo "copy" (defecto): los originales quedan intactos.
- Modo "move": primero se COPIA todo al destino y se verifica el tamaño;
  los originales solo se retiran al final (finalize_move), cuando ya hay
  copia verificada y el reenlazado terminó. Si algo falla a mitad, los
  originales siguen en su sitio y el manifest permite deshacer.
- Nunca se sobrescribe: las colisiones de nombre se renombran.
- Deshacer: en modo copy borra lo copiado; en modo move devuelve cada
  archivo a su ruta original sin pisar nada que haya ocupado su lugar.
"""
from __future__ import annotations

import json
import shutil
import os
import tempfile
from . import __version__
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .models import CATEGORY_FOLDERS, AssetReference

MANIFEST_NAME = "manifest.json"
MODES = ("copy", "move")


def validate_mode(mode: str) -> str:
    if mode not in MODES:
        raise ValueError(f"Modo no válido: {mode!r} (usa 'copy' o 'move')")
    return mode


@dataclass
class PlanItem:
    source: str | None
    destination: str
    category: str
    name: str
    status: str               # listo|faltante|ambiguo|proyecto|ya_en_destino
    original_path: str = ""

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class Plan:
    project_path: str
    project_root: str         # carpeta destino del proyecto organizado
    items: list[PlanItem] = field(default_factory=list)
    mode: str = "copy"        # "copy" | "move"

    @property
    def copyable(self) -> list[PlanItem]:
        return [i for i in self.items if i.source]

    def to_dict(self) -> dict:
        return {
            "proyecto": self.project_path,
            "destino": self.project_root,
            "modo": self.mode,
            "archivos": [i.to_dict() for i in self.items],
        }


def _unique_destination(destination: Path, planned: set[str]) -> Path:
    """Evita sobrescribir: si el destino existe o ya está planeado, renombra."""
    candidate = destination
    counter = 2
    while candidate.exists() or str(candidate).lower() in planned:
        candidate = destination.with_name(
            f"{destination.stem} ({counter}){destination.suffix}")
        counter += 1
    planned.add(str(candidate).lower())
    return candidate


def _same_path(a: str | Path, b: str | Path) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return str(a).lower() == str(b).lower()


def _is_inside(path: str | Path, folder: str | Path) -> bool:
    try:
        Path(path).resolve().relative_to(Path(folder).resolve())
        return True
    except (ValueError, OSError):
        return False


def build_plan(project_path: str | Path, assets: list[AssetReference],
               destination_root: str | Path, mode: str = "copy") -> Plan:
    mode = validate_mode(mode)
    project_path = Path(project_path)
    project_root = Path(destination_root).expanduser() / project_path.stem
    plan = Plan(project_path=str(project_path),
                project_root=str(project_root), mode=mode)
    planned: set[str] = set()

    def plan_item(source: str | None, intended: Path, category: str,
                  name: str, status: str, original_path: str) -> PlanItem:
        # Si el archivo ya está exactamente donde iría (o ya vive dentro de
        # la estructura destino), no se toca: destino = su ubicación actual.
        if source and (_same_path(source, intended)
                       or _is_inside(source, project_root)):
            planned.add(str(Path(source)).lower())
            return PlanItem(source=source, destination=str(source),
                            category=category, name=name,
                            status="ya_en_destino",
                            original_path=original_path)
        destination = _unique_destination(intended, planned)
        return PlanItem(source=source, destination=str(destination),
                        category=category, name=name, status=status,
                        original_path=original_path)

    # El archivo de proyecto va a 001 Proyecto.
    plan.items.append(plan_item(
        str(project_path),
        project_root / CATEGORY_FOLDERS["proyecto"] / project_path.name,
        "proyecto", project_path.name, "proyecto", str(project_path)))

    for asset in assets:
        folder = CATEGORY_FOLDERS.get(asset.category, CATEGORY_FOLDERS["otros"])
        plan.items.append(plan_item(
            asset.source_path,
            project_root / folder / asset.name,
            asset.category, asset.name,
            "listo" if asset.source_path else asset.status,
            asset.original_path))
    return plan


def _write_manifest(plan: Plan, entries: list[dict]) -> dict:
    manifest = {
        "app": "Archiva",
        "version": __version__,
        "modo": plan.mode,
        "creado": datetime.now(timezone.utc).isoformat(),
        "proyecto_original": plan.project_path,
        "carpeta_organizada": plan.project_root,
        "archivos": entries,
    }
    manifest_path = Path(plan.project_root) / MANIFEST_NAME
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    # Cada operación conserva su propio historial de recuperación.
    number = 1
    while True:
        try:
            manifest_path.touch(exist_ok=False)
            break
        except FileExistsError:
            number += 1
            manifest_path = manifest_path.with_name(f"manifest-{number}.json")
    manifest["manifest"] = str(manifest_path)
    save_manifest(manifest)
    return manifest


def save_manifest(manifest: dict) -> None:
    """Reescribe el manifest en disco (sin la clave interna 'manifest')."""
    saved = {k: v for k, v in manifest.items() if k != "manifest"}
    target = Path(manifest["manifest"])
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False,
                                     mode="w", encoding="utf-8") as f:
        tmp = Path(f.name)
        try:
            json.dump(saved, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def apply_plan(plan: Plan, mode: str | None = None,
               defer_move_removal: bool = False, progress=None) -> dict:
    """Recopila los archivos del plan en el destino y escribe manifest.json.

    Siempre copia primero y verifica tamaños. En modo "move" los originales
    se retiran después (aquí mismo, salvo defer_move_removal=True, que lo
    deja para finalize_move tras el reenlazado).
    """
    mode = validate_mode(mode or plan.mode)
    plan.mode = mode
    entries = []
    done_sources: dict[str, str] = {}   # origen -> destino ya recopilado
    for number, item in enumerate(plan.items, 1):
        if progress:
            progress(f"Copiando {number} de {len(plan.items)} · {item.name}")
        entry = {
            "origen": item.source,
            "ruta_original_en_proyecto": item.original_path,
            "destino": item.destination,
            "categoria": item.category,
            "estado": item.status,
            "modo": mode,
            "tamano": None,
            "original_retirado": False,
        }
        if item.source and item.status == "ya_en_destino":
            entry["estado"] = "ya_en_destino"
            entry["tamano"] = Path(item.source).stat().st_size
        elif item.source:
            destination = Path(item.destination)
            destination.parent.mkdir(parents=True, exist_ok=True)
            # Si dos referencias apuntan al mismo origen y en modo move el
            # original ya se retiró, se copia desde el primer destino.
            source = item.source
            if not Path(source).is_file() and source in done_sources:
                source = done_sources[source]
            if not _is_inside(destination, plan.project_root):
                raise ValueError("Destino fuera del proyecto. Elige otra carpeta.")
            before = Path(source).stat()
            with destination.open("xb"):
                pass
            try:
                shutil.copy2(source, destination)
                after = Path(source).stat()
                if (before.st_size, before.st_mtime_ns, before.st_ino) != (
                        after.st_size, after.st_mtime_ns, after.st_ino):
                    raise OSError("El archivo cambió durante la copia. Repite el análisis.")
                entry["origen_ns"] = after.st_mtime_ns
                entry["destino_ns"] = destination.stat().st_mtime_ns
            except BaseException:
                destination.unlink(missing_ok=True)
                raise
            copied_size = destination.stat().st_size
            source_size = Path(source).stat().st_size
            entry["tamano"] = copied_size
            entry["estado"] = ("copiado" if copied_size == source_size
                               else "error_tamano")
            if entry["estado"] == "copiado":
                done_sources[item.source] = str(destination)
        entries.append(entry)

    # Manifest utilizable ANTES de retirar ningún original.
    manifest = _write_manifest(plan, entries)
    if any(e["estado"] == "error_tamano" for e in entries):
        raise OSError(f"Copia incompleta. Se conservaron los originales. Revisa {manifest['manifest']}")
    if mode == "move" and not defer_move_removal:
        finalize_move(plan, manifest)
    return manifest


def finalize_move(plan: Plan, manifest: dict) -> dict:
    """Retira los originales ya copiados y verificados (solo modo move).

    Se llama cuando la copia y el reenlazado ya terminaron. Cada retiro se
    registra en el manifest; si uno falla, queda como "copiado_sin_retirar"
    y el resto sigue: el manifest siempre refleja el estado real.
    """
    if plan.mode != "move":
        return manifest
    seen_sources: set[str] = set()
    for entry in manifest.get("archivos", []):
        if entry.get("estado") not in ("copiado", "reenlazado") \
                or entry.get("modo") != "move":
            continue
        source = entry.get("origen")
        if not source or source in seen_sources:
            if source:
                entry["original_retirado"] = True
            continue
        seen_sources.add(source)
        if _same_path(source, entry.get("destino") or ""):
            entry["estado"] = "ya_en_destino"
            continue
        try:
            if (Path(source).stat().st_mtime_ns != entry.get("origen_ns")
                    or Path(entry["destino"]).stat().st_size != entry["tamano"]
                    or Path(entry["destino"]).stat().st_mtime_ns != entry.get("destino_ns")):
                raise OSError("El archivo cambió después de la copia")
            Path(source).unlink()
            entry["estado"] = "movido"
            entry["original_retirado"] = True
        except OSError as error:
            entry["estado"] = "copiado_sin_retirar"
            entry["error"] = f"No se pudo retirar el original: {error}"
    save_manifest(manifest)
    return manifest


def _relink_back(manifest: dict, project_destination: Path) -> None:
    """Reenlaza el proyecto único de vuelta a las rutas originales.

    Mejor esfuerzo: si falla, el proyecto se devuelve tal cual (sigue
    siendo el archivo del usuario, solo con rutas a la carpeta destino).
    """
    from .relink import relink_project
    mapping = {}
    for entry in manifest.get("archivos", []):
        destino, origen = entry.get("destino"), entry.get("origen")
        if destino and origen and entry.get("categoria") != "proyecto":
            mapping[destino] = origen
            original = entry.get("ruta_original_en_proyecto")
            if original:
                mapping[destino] = origen
    if not mapping:
        return
    try:
        relink_project(project_destination, mapping,
                       project_destination.parent,
                       destination_path=project_destination)
    except Exception:
        pass


def undo(manifest_path: str | Path) -> dict:
    """Deshace una organización según el manifest.

    - Modo copy: borra lo copiado (incluido el único proyecto destino,
      reenlazado o copia exacta), solo si el tamaño coincide.
    - Modo move: devuelve cada archivo a su ruta original, recreando
      carpetas; si algo nuevo ocupó ese lugar, reporta conflicto y no pisa.
      El proyecto único reenlazado se reenlaza de vuelta a las rutas
      originales antes de devolverlo, para que no quede apuntando a la
      carpeta organizada que se está deshaciendo.
    """
    manifest_path = Path(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    root = manifest_path.resolve().parent
    if manifest.get("app") != "Archiva" or Path(manifest["carpeta_organizada"]).resolve() != root:
        raise ValueError("El registro no pertenece a esta carpeta organizada.")
    deleted, returned, skipped = [], [], []
    for entry in reversed(manifest.get("archivos", [])):
        destination = Path(entry.get("destino") or "")
        origin = entry.get("origen")
        expected_size = entry.get("tamano")
        estado = entry.get("estado")
        modo = entry.get("modo", "copy")
        if estado in ("ya_en_destino", "faltante", "ambiguo", "error_tamano"):
            continue
        if (not _is_inside(destination, root) or destination.is_symlink()
                or (destination.is_file() and "destino_ns" in entry
                    and destination.stat().st_mtime_ns != entry["destino_ns"])):
            skipped.append({"destino": str(destination), "motivo": "ruta externa o archivo modificado"})
            continue
        if modo == "move" and estado == "movido":
            if not destination.is_file():
                skipped.append({"destino": str(destination),
                                "motivo": "ya no existe en el destino"})
            elif expected_size is not None \
                    and destination.stat().st_size != expected_size:
                skipped.append({"destino": str(destination),
                                "motivo": "el tamaño cambió; no se devuelve "
                                          "por seguridad"})
            elif origin and os.path.lexists(origin):
                skipped.append({"destino": str(destination),
                                "motivo": f"conflicto: ya existe algo en la "
                                          f"ruta original ({origin}); "
                                          f"no se sobrescribe"})
            elif origin:
                if entry.get("categoria") == "proyecto" and \
                        manifest.get("proyecto_tipo") == "reenlazado":
                    _relink_back(manifest, destination)
                Path(origin).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(destination), origin)
                returned.append(origin)
            continue
        if estado not in ("copiado", "reenlazado", "copiado_sin_retirar"):
            continue
        if not destination.is_file():
            skipped.append({"destino": str(destination), "motivo": "ya no existe"})
        elif expected_size is not None and destination.stat().st_size != expected_size:
            skipped.append({"destino": str(destination),
                            "motivo": "el tamaño cambió; no se borra por seguridad"})
        else:
            destination.unlink()
            deleted.append(str(destination))
    # Limpia carpetas que hayan quedado vacías (sin forzar).
    # Solo retirar directorios vacíos asociados a archivos de esta operación.
    for entry in manifest.get("archivos", []):
        folder = Path(entry.get("destino") or "").parent.resolve()
        while folder != root and _is_inside(folder, root):
            try:
                folder.rmdir()
            except OSError:
                break
            folder = folder.parent
    return {"borrados": deleted, "devueltos": returned, "omitidos": skipped}
