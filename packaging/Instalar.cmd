@echo off
setlocal
pushd "%~dp0" || exit /b 1
title Archiva para Windows x64
echo Archiva - Preparacion de la aplicacion portable
echo Se necesita Internet. Deja esta ventana abierta hasta que se inicie Archiva.
set "PY=%LocalAppData%\Programs\Python\Python313\python.exe"
if exist "%PY%" goto local
py -3.13 -c "import sys" >nul 2>&1 && goto launcher
python -c "import sys;sys.exit(sys.version_info[:2] != (3,13))" >nul 2>&1 && goto pathpython
where winget >nul 2>&1 || goto missing
choice /C SN /M "Se necesita Python 3.13 x64. Quieres instalarlo para tu usuario con WinGet"
if errorlevel 2 goto failed
winget install --id Python.Python.3.13 --exact --source winget --scope user --architecture x64 || goto missing
if exist "%PY%" goto local
py -3.13 -c "import sys" >nul 2>&1 && goto launcher
:missing
echo Instala Python 3.13 de 64 bits desde https://www.python.org/downloads/windows/ y vuelve a abrir Instalar.cmd.
goto failed
:local
"%PY%" -I codigo\packaging\portable.py
goto result
:launcher
py -3.13 -I codigo\packaging\portable.py
goto result
:pathpython
python -I codigo\packaging\portable.py
:result
if errorlevel 1 goto failed
popd
exit /b 0
:failed
echo No se completo la instalacion. Revisa el mensaje anterior.
pause
popd
exit /b 1
