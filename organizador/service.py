"""Orquestación compartida por CLI y GUI: analizar y organizar."""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable

from .models import AssetReference
from .organizer import (Plan, apply_plan, build_plan, finalize_move,
                        save_manifest, validate_mode)
from .parsers import editor_name, parse_project
from .relink import relink_project
from .scanner import locate_missing
from .trash import send_to_trash


def analyze(project_path: str | Path,
            search_folders: Iterable[str | Path] = (),
            progress: Callable[[str], None] | None = None,
            cancelled: Callable[[], bool] | None = None) -> list[AssetReference]:
    project_path = Path(project_path)
    assets = parse_project(project_path)
    if project_path.suffix.lower() == ".drp" and project_path.parent.name == "001 Proyecto":
        from .models import CATEGORY_FOLDERS
        root = project_path.parent.parent
        from collections import Counter
        names = Counter(a.name.casefold() for a in assets)
        for a in assets:
            candidate = root / CATEGORY_FOLDERS[a.category] / a.name
            if (names[a.name.casefold()] == 1 and not a.candidates and candidate.is_file()
                    and not candidate.is_symlink() and candidate.resolve().is_relative_to(root.resolve())
                    and (not a.exists or a.resolved_original.stat().st_size == candidate.stat().st_size)):
                a.found_path = str(candidate)
                a.refresh_status()
    return locate_missing(assets, list(search_folders),
                          progress=progress, cancelled=cancelled)


def summary(assets: list[AssetReference]) -> dict:
    counts: dict[str, int] = {}
    total_size = 0
    for asset in assets:
        counts[asset.status] = counts.get(asset.status, 0) + 1
        if asset.source_path and asset.size:
            total_size += asset.size
    return {"total": len(assets), "por_estado": counts,
            "tamano_localizado_bytes": total_size}


def apply_ambiguous_choices(
        assets: list[AssetReference],
        choices: dict[str, str | None] | None) -> int:
    """Aplica elecciones del usuario para archivos ambiguos.

    ``choices`` mapea la ruta original del activo al candidato elegido
    (debe estar entre sus candidatos) o None para saltarlo. El elegido
    pasa a "localizado" y se organiza como cualquier localizado; el
    resto queda ambiguo y fuera, como siempre. Devuelve cuántos se
    resolvieron. No toca disco: solo el modelo en memoria, así que el
    manifest y el deshacer no cambian de forma.
    """
    if not choices:
        return 0
    resolved = 0
    for asset in assets:
        if asset.status != "ambiguo" or asset.original_path not in choices:
            continue
        chosen = choices[asset.original_path]
        if chosen and chosen in asset.candidates:
            asset.found_path = chosen
            asset.candidates = []
            asset.refresh_status()
            resolved += 1
    return resolved


def review_snapshot(assets):
    return [(a.original_path, a.status, a.found_path, sorted(a.candidates))
            for a in assets]


def organize(project_path: str | Path, destination_root: str | Path,
             search_folders: Iterable[str | Path] = (),
             apply: bool = False,
             mode: str = "copy",
             delete_original_project: bool = False,
             ambiguous_choices: dict[str, str | None] | None = None,
             trash_dir: str | Path | None = None,
             progress: Callable[[str], None] | None = None,
             cancelled: Callable[[], bool] | None = None,
             reviewed: list | None = None) -> dict:
    """Organiza el proyecto en modo "copy" (defecto) o "move".

    Con apply=False solo devuelve el plan (dry-run, no escribe nada).
    En 001 Proyecto queda UN solo archivo de proyecto con su nombre
    original: el reenlazado a las rutas nuevas cuando es posible
    (DaVinci/Premiere/.aepx) o la copia exacta si no (.aep/fallo). Nunca
    coexisten "nombre.ext" y "nombre_ordenado.ext".
    En modo move el orden es seguro: copiar y verificar todo, generar el
    proyecto reenlazado leyendo el original, y solo al final retirar los
    originales. Si el reenlazado falla, los originales se quedan donde
    estaban y el resultado reporta el estado parcial con manifest usable.
    Con delete_original_project (solo modo copy) el proyecto original de
    origen se envía a la papelera del sistema únicamente tras organizar
    y verificar con éxito; si algo falla o queda parcial, no se toca.
    `trash_dir` es inyectable para pruebas.
    """
    mode = validate_mode(mode)
    project_path = Path(project_path)
    assets = analyze(project_path, search_folders,
                     progress=progress, cancelled=cancelled)
    if cancelled and cancelled():
        raise InterruptedError("Operación cancelada antes de copiar.")
    if reviewed is not None and reviewed != review_snapshot(assets):
        raise ValueError("Los recursos cambiaron desde la vista previa. Vuelve a analizar el proyecto.")
    resolved = apply_ambiguous_choices(assets, ambiguous_choices)
    plan: Plan = build_plan(project_path, assets, destination_root, mode=mode)
    result: dict = {
        "editor": editor_name(project_path),
        "proyecto": str(project_path),
        "modo": mode,
        "eliminar_proyecto_original": bool(delete_original_project),
        "resumen": summary(assets),
        "ambiguos_resueltos": resolved,
        "plan": plan.to_dict(),
        "aplicado": False,
    }
    if not apply:
        return result

    manifest = apply_plan(plan, mode=mode, defer_move_removal=True, progress=progress)

    # Mapa ruta original -> destino recopilado, para reenlazar.
    mapping: dict[str, str] = {}
    for item, asset in zip(plan.items[1:], assets):
        if item.source:
            mapping[asset.original_path] = item.destination
            if asset.source_path and asset.source_path != asset.original_path:
                mapping[asset.source_path] = item.destination

    # El único proyecto destino: la entrada "proyecto" del plan/manifest.
    project_entry = manifest["archivos"][0]
    project_destination = Path(project_entry["destino"])
    project_dir = project_destination.parent
    relink_error = None
    try:
        if project_entry["estado"] == "ya_en_destino":
            relinked, note = None, "El proyecto ya estaba en el destino y se conservó intacto."
        else:
            relinked, note = relink_project(
                project_path, mapping, project_dir,
                destination_path=project_destination)
    except Exception as error:  # estado parcial: no retirar originales
        relinked, note = None, (
            f"No se pudo reenlazar el proyecto ({error}); queda la copia "
            f"exacta con su nombre original en 001 Proyecto.")
        relink_error = str(error)
    if project_path.suffix.lower() == ".drp" and not relink_error:
        from .drp import pool_paths
        refs = pool_paths(project_destination)
        if any(not Path(p).is_file() for p in refs) or any(not a.source_path for a in assets):
            relink_error = "Quedan medios sin localizar. Se conservaron los originales."
            note += " " + relink_error
        manifest["referencias_pool"] = len(refs)
        manifest["referencias_disponibles"] = sum(Path(p).is_file() for p in refs)
    result["nota_reenlace"] = note
    result["proyecto_destino"] = str(project_destination)
    if relinked is not None:
        # Mismo archivo y nombre: solo cambia su contenido y su estado.
        project_entry["destino_ns"] = project_destination.stat().st_mtime_ns
        project_entry["estado"] = "reenlazado"
        project_entry["tamano"] = project_destination.stat().st_size
        result["proyecto_tipo"] = "reenlazado"
        result["proyecto_reenlazado"] = str(project_destination)
    else:
        result["proyecto_tipo"] = "copia_exacta"
    manifest["proyecto_destino"] = result["proyecto_destino"]
    manifest["proyecto_tipo"] = result["proyecto_tipo"]
    save_manifest(manifest)

    if relink_error is not None:
        result["error_reenlace"] = relink_error
        result["parcial"] = True
        # Sin reenlazado no retiramos originales en modo move ni enviamos
        # el proyecto original a la papelera: el usuario conserva todo y
        # puede deshacer con el manifest.
    elif mode == "move":
        finalize_move(plan, manifest)
        result["parcial"] = any(e["estado"] == "copiado_sin_retirar"
                                 for e in manifest["archivos"])
        result["plan"] = plan.to_dict()

    # Casilla "eliminar el proyecto original": solo modo copy, solo tras
    # éxito verificado, y a la papelera (nunca borrado permanente).
    if delete_original_project:
        elimination = {
            "solicitado": True,
            "eliminado": False,
            "ruta_original": str(project_path),
            "papelera": None,
            "error": None,
        }
        if mode == "move":
            elimination["error"] = (
                "No aplica en modo Mover: el proyecto original ya se "
                "trasladó a la carpeta organizada.")
        elif result.get("parcial"):
            elimination["error"] = (
                "No se eliminó el proyecto original porque la "
                "organización quedó parcial.")
        elif project_entry.get("estado") == "ya_en_destino" or \
                _same_file(project_path, project_destination):
            elimination["error"] = (
                "No se eliminó: el proyecto ya vivía dentro de la "
                "carpeta organizada.")
        elif project_path.stat().st_mtime_ns != project_entry.get("origen_ns"):
            elimination["error"] = "El proyecto cambió. Se conservó el original."
        elif not project_destination.is_file() or \
                project_destination.stat().st_size == 0:
            elimination["error"] = (
                "No se eliminó el proyecto original porque no se pudo "
                "verificar el proyecto en la carpeta nueva.")
        else:
            ok, trash_destination, error = send_to_trash(
                project_path, trash_dir=trash_dir)
            elimination["eliminado"] = ok
            elimination["papelera"] = trash_destination
            elimination["error"] = error
        manifest["proyecto_original_eliminacion"] = elimination
        save_manifest(manifest)
        result["proyecto_original_eliminado"] = elimination["eliminado"]
        result["proyecto_original_papelera"] = elimination["papelera"]
        result["nota_eliminacion_original"] = (
            f"El proyecto original se envió a la papelera: "
            f"{elimination['papelera']}" if elimination["eliminado"]
            else elimination["error"])

    result["aplicado"] = True
    result["manifest"] = manifest["manifest"]
    result["archivos"] = manifest["archivos"]
    return result


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return str(a).lower() == str(b).lower()


def repair_drp(project, assets, progress=None):
    """Crea una copia hermana sin mover medios ni sustituir proyectos anteriores."""
    from .drp import pool_paths
    from .relink import relink_project
    project = Path(project)
    if project.suffix.lower() != ".drp":
        raise ValueError("Elige un proyecto de DaVinci Resolve.")
    current = parse_project(project)
    if {a.original_path for a in current} != {a.original_path for a in assets}:
        raise ValueError("El proyecto cambió. Vuelve a analizarlo antes de reparar.")
    mapping = {a.original_path: str(Path(a.source_path).absolute())
               for a in assets if a.source_path}
    if not mapping:
        raise ValueError("No hay medios disponibles. Añade la carpeta de los archivos y vuelve a analizar.")
    if progress:
        progress("Verificando las referencias de DaVinci Resolve…")
    refs = pool_paths(project)
    if refs and not any(p in mapping for p in refs):
        raise ValueError("No se localizó ningún clip del Media Pool. Comprueba las carpetas de búsqueda.")
    i = 1
    while True:
        suffix = "" if i == 1 else f" {i}"
        out = project.with_name(f"{project.stem} — Enlazado{suffix}.drp")
        try:
            out.touch(exist_ok=False)
            break
        except FileExistsError:
            i += 1
    try:
        _, note = relink_project(project, mapping, project.parent, destination_path=out)
    except BaseException:
        out.unlink(missing_ok=True)
        raise
    return out, note, len(assets) - len(mapping)
