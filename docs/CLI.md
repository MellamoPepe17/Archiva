## Uso — línea de comandos

```bash
# 1) Analizar: qué archivos usa el proyecto y cuáles faltan
python archiva.py analizar "MiProyecto.drp" \
    --buscar-en ~/Desktop --buscar-en ~/Downloads

# 2) Organizar en seco (dry-run: no copia nada, solo muestra el plan)
python archiva.py organizar "MiProyecto.drp" \
    --destino ~/ProyectosOrdenados \
    --buscar-en ~/Desktop --buscar-en ~/Downloads

# 3) Organizar de verdad COPIANDO (originales intactos)
python archiva.py organizar "MiProyecto.drp" \
    --destino ~/ProyectosOrdenados \
    --buscar-en ~/Desktop --buscar-en ~/Downloads --aplicar

# 3b) Organizar MOVIENDO (los originales salen de su sitio; deshacible)
python archiva.py organizar "MiProyecto.drp" \
    --destino ~/ProyectosOrdenados \
    --buscar-en ~/Desktop --buscar-en ~/Downloads --mover --aplicar

# 4) Deshacer una organización (borra copias y devuelve movidos)
python archiva.py deshacer \
    ~/ProyectosOrdenados/MiProyecto/manifest.json
```

En Windows usa las rutas con `\` y `python` o `py` según tu instalación.
Todas las salidas aceptan `--json` para procesarlas con otros programas.

