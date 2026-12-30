"""CLI de Archiva en español: analizar, organizar (copiar o mover, dry-run por
defecto) y deshacer."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .organizer import undo
from .parsers import editor_name
from .service import analyze, organize, summary


def _format_size(size: int | None) -> str:
    if size is None:
        return "?"
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def _print_assets(assets) -> None:
    for asset in assets:
        icon = {"encontrado": "OK ", "localizado": "LOC",
                "faltante": "FAL", "ambiguo": "AMB"}.get(asset.status, " ? ")
        print(f"[{icon}] {asset.category:14s} {asset.name}  "
              f"({_format_size(asset.size)}, confianza {asset.confidence:.2f})")
        if asset.status == "localizado":
            print(f"       original: {asset.original_path}")
            print(f"       encontrado en: {asset.found_path}")
        elif asset.status == "ambiguo":
            for candidate in asset.candidates:
                print(f"       candidato: {candidate}")
        elif asset.status == "faltante":
            print(f"       ruta en proyecto: {asset.original_path}")


def cmd_analizar(args) -> int:
    assets = analyze(args.proyecto, args.buscar_en or [])
    if args.json:
        print(json.dumps({
            "editor": editor_name(args.proyecto),
            "proyecto": args.proyecto,
            "resumen": summary(assets),
            "archivos": [a.to_dict() for a in assets],
        }, ensure_ascii=False, indent=2))
        return 0
    print(f"Proyecto: {args.proyecto} ({editor_name(args.proyecto)})")
    _print_assets(assets)
    info = summary(assets)
    print(f"\nTotal: {info['total']} archivos | {info['por_estado']} | "
          f"localizado: {_format_size(info['tamano_localizado_bytes'])}")
    return 0


def cmd_organizar(args) -> int:
    mode = "move" if args.mover else "copy"
    result = organize(args.proyecto, args.destino, args.buscar_en or [],
                      apply=args.aplicar, mode=mode,
                      delete_original_project=args.eliminar_proyecto_original)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    verbo = "MOVER" if result["modo"] == "move" else "COPIAR"
    if result["aplicado"]:
        estado = f"APLICADO ({verbo})"
    else:
        estado = f"DRY-RUN {verbo} (no se copió ni se movió nada)"
    print(f"Organizar [{estado}] — {result['editor']}: {result['proyecto']}")
    for item in result["plan"]["archivos"]:
        mark = "->" if item["source"] else "!!"
        print(f"  {mark} [{item['status']}] {item['name']}")
        print(f"       destino: {item['destination']}")
    info = result["resumen"]
    print(f"\nTotal: {info['total']} archivos | {info['por_estado']}")
    if result["aplicado"]:
        print(f"Manifest: {result['manifest']}")
        if result.get("proyecto_destino"):
            tipo = ("reenlazado" if result.get("proyecto_tipo") == "reenlazado"
                    else "copia exacta")
            print(f"Proyecto en la carpeta nueva ({tipo}, único, con su "
                  f"nombre original): {result['proyecto_destino']}")
        if result.get("nota_reenlace"):
            print(result["nota_reenlace"])
        if result.get("nota_eliminacion_original"):
            print(result["nota_eliminacion_original"])
    else:
        accion = "mover" if result["modo"] == "move" else "copiar"
        print(f"\nPara {accion} de verdad, repite el comando con --aplicar")
        if result["modo"] == "move":
            print("OJO: en modo MOVER los originales saldrán de su ubicación "
                  "actual y quedarán solo en la estructura organizada "
                  "(puedes deshacer con el manifest).")
        if args.eliminar_proyecto_original and result["modo"] == "copy":
            print(f"OJO: al aplicar, el proyecto original ({args.proyecto}) "
                  "se enviará a la papelera del sistema tras organizar y "
                  "verificar con éxito.")
    return 0


def cmd_deshacer(args) -> int:
    result = undo(args.manifest)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    print(f"Borrados (copias): {len(result['borrados'])}")
    for path in result["borrados"]:
        print(f"  - {path}")
    print(f"Devueltos a su origen (movidos): {len(result.get('devueltos', []))}")
    for path in result.get("devueltos", []):
        print(f"  - {path}")
    for skipped in result["omitidos"]:
        print(f"  omitido: {skipped['destino']} ({skipped['motivo']})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="archiva",
        description="Archiva: recopila y ordena los archivos "
                    "de proyectos de DaVinci, Premiere y After Effects. "
                    "En modo copiar tus originales quedan intactos; en "
                    "modo mover se trasladan con confirmación y deshacer.")
    from . import __version__
    parser.add_argument("--version", action="version", version="Archiva " + __version__)
    sub = parser.add_subparsers(dest="comando", required=True)

    p_analizar = sub.add_parser("analizar", help="Lista los archivos que usa el proyecto")
    p_analizar.add_argument("proyecto", help="Ruta al .drp, .prproj, .aep o .aepx")
    p_analizar.add_argument("--buscar-en", action="append", metavar="CARPETA",
                            help="Carpeta donde buscar archivos faltantes (repetible)")
    p_analizar.add_argument("--json", action="store_true", help="Salida en JSON")
    p_analizar.set_defaults(func=cmd_analizar)

    p_org = sub.add_parser("organizar", help="Vista previa o recopilación ordenada, copiando o moviendo (dry-run por defecto)")
    p_org.add_argument("proyecto", help="Ruta al .drp, .prproj, .aep o .aepx")
    p_org.add_argument("--destino", required=True,
                       help="Carpeta donde se creará la estructura organizada")
    p_org.add_argument("--buscar-en", action="append", metavar="CARPETA",
                       help="Carpeta donde buscar archivos faltantes (repetible)")
    p_org.add_argument("--aplicar", action="store_true",
                       help="Aplica de verdad (sin esto es solo vista previa)")
    modo = p_org.add_mutually_exclusive_group()
    modo.add_argument("--copiar", action="store_true",
                      help="Copia los archivos; los originales quedan intactos (defecto)")
    modo.add_argument("--mover", action="store_true",
                      help="Mueve los archivos: saldrán de su ubicación actual "
                           "y quedarán solo en la estructura organizada "
                           "(deshacible con el manifest)")
    p_org.add_argument("--eliminar-proyecto-original", action="store_true",
                       help="Solo en modo copiar: tras organizar y verificar "
                            "con éxito, envía el proyecto original de su "
                            "carpeta de origen a la papelera del sistema "
                            "(nunca borrado permanente; no aplica a medios)")
    p_org.add_argument("--json", action="store_true", help="Salida en JSON")
    p_org.set_defaults(func=cmd_organizar)

    p_undo = sub.add_parser("deshacer", help="Deshace según un manifest.json: borra las copias y devuelve los movidos a su origen")
    p_undo.add_argument("manifest", help="Ruta al manifest.json de la organización")
    p_undo.add_argument("--json", action="store_true", help="Salida en JSON")
    p_undo.set_defaults(func=cmd_deshacer)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
