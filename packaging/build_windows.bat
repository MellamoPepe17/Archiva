@echo off
setlocal
cd /d "%~dp0.."
python packaging\make_icon.py || exit /b 1
python -m PyInstaller --noconfirm --windowed --name Archiva --icon packaging\archiva.png --add-data "organizador\assets\fonts;organizador\assets\fonts" --add-data "LICENSE;." --add-data "THIRD_PARTY.md;." archiva.py || exit /b 1
echo Lista la carpeta dist\Archiva
