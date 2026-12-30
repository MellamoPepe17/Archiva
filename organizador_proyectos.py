"""Compatibilidad: el lanzador ahora es archiva.py (la app se llama Archiva).

Este archivo se conserva para que comandos antiguos sigan funcionando:
  python organizador_proyectos.py   ==   python archiva.py
"""
from archiva import main

if __name__ == "__main__":
    raise SystemExit(main())
