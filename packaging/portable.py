"""Prepara una copia portable con el Python del equipo Windows."""
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import venv

ROOT = Path(__file__).resolve().parents[1]


def main():
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64") or sys.maxsize <= 2**32:
        raise SystemExit("Se requiere Windows x64 y Python de 64 bits.")
    output = ROOT.parent / "Archiva"
    exe = output / "Archiva.exe"
    if output.exists():
        if exe.is_file():
            os.startfile(str(exe))
            return
        raise SystemExit("Ya existe una carpeta Archiva incompleta. Extrae el ZIP en otra carpeta.")
    with tempfile.TemporaryDirectory(prefix="archiva-") as tmp:
        work = Path(tmp)
        print("Preparando componentes de Archiva...", flush=True)
        venv.create(work / "env", with_pip=True)
        python = work / "env" / "Scripts" / "python.exe"
        subprocess.run([python, "-m", "pip", "install", "--only-binary=:all:",
                        "-r", ROOT / "packaging" / "windows.txt"], check=True)
        with tempfile.TemporaryDirectory(dir=ROOT.parent, prefix="preparando-") as stage:
            subprocess.run([python, "-m", "PyInstaller", "--windowed", "--noupx",
                            "--log-level", "WARN", "--name", "Archiva",
                            "--distpath", stage, "--workpath", work / "build",
                            "--specpath", work, "--icon", ROOT / "packaging" / "archiva.png",
                            "--add-data", f"{ROOT / 'organizador/assets/fonts'};organizador/assets/fonts",
                            "--add-data", f"{ROOT / 'LICENSE'};.",
                            "--add-data", f"{ROOT / 'THIRD_PARTY.md'};.",
                            ROOT / "archiva.py"], cwd=ROOT, check=True)
            folder = Path(stage) / "Archiva"
            print("Comprobando inicio y soporte para DaVinci Resolve...", flush=True)
            subprocess.run([folder / "Archiva.exe", "--smoke-test"], cwd=folder,
                           check=True, timeout=90)
            folder.rename(output)
    print(f"Listo. Abre {exe}", flush=True)
    os.startfile(str(exe))


if __name__ == "__main__":
    main()
