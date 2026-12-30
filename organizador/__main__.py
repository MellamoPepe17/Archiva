"""Punto de entrada: `python -m organizador` (CLI) o `--gui`."""
import sys

if __name__ == "__main__":
    if "--gui" in sys.argv:
        from .gui import main
        raise SystemExit(main())
    from .cli import main
    raise SystemExit(main())
