# Verificación 0.10.0

Se procesaron seis archivos DRP de prueba locales en copias temporales. Se releyeron
132 referencias de Media Pool tras cambiar sus destinos a rutas de prueba y se
comprobó la integridad ZIP. El ensayo de rutas no supone que existan los medios.
En una segunda prueba con archivos disponibles, el informe de reparación distinguió
resultados completos y parciales. Ningún proyecto del usuario se incluye en el repositorio.

Se actualizó la interfaz Qt con estructura de barra lateral y espacio de trabajo,
tipografía del sistema y navegación de macOS. Las capturas en docs se hicieron con
Qt offscreen y datos ficticios. No se probó la reproducción dentro de Resolve.

# Auditoría de Archiva 0.8 y verificación de 0.9.0

## Objetivo y prioridades

Un editor que termina un rodaje necesita entregar o respaldar un proyecto sin perder
medios compartidos. El éxito se comprueba al abrir la copia en el editor, verificar los
vínculos y conocer qué quedó fuera. La frecuencia de uso es una hipótesis por validar.
Para un primer uso conviene copiar. Para trabajo recurrente se conservan carpetas y ajustes.

Se tomó como referencia el [Administrador de proyectos de Premiere](https://helpx.adobe.com/premiere/desktop/organize-media/transfer-files/copy-transcode-or-archive-project.html)
para separar recopilación y revisión. Los [principios de Apple](https://developer.apple.com/design/human-interface-guidelines/design-principles/)
orientaron la posición estable del destino, el foco visible y la reducción de movimiento.
El orden de intervención fue proteger originales, corregir el cierre sin pantalla,
agilizar búsqueda y vista previa y finalmente preparar la distribución.

## Arquitectura

archiva.py elige CLI o ventanas. organizador/gui_qt.py reúne Qt Widgets, pintura
de la bandeja, diálogos y QThread. native_glass.py conecta con AppKit mediante
PyObjC y con Windows mediante DWM. app_settings.py usa QSettings. gui.py es el
respaldo Tkinter. service.py conecta parsers, models, scanner, organizer, relink y
trash. La capa de datos procesa XML, ZIP, gzip y rutas binarias. updates.py consulta
GitHub opcionalmente. No se detectaron llamadas a modelos de IA ni analítica.

## Hallazgos y decisiones

| En 0.8 | Cambio | Comprobación |
|---|---|---|
| Se trataba un identificador Qt sin pantalla como NSView | Verificar Cocoa antes de activar el cristal | Se reprodujo la caída de la suite y se corrigió |
| Tabla con 45 ms adicionales por fila | 180 ms y 4 ms de desfase hasta 24 filas, sin animación para listas mayores | Caso de 1,000 filas |
| Índice de todos los nombres | Retener solo coincidencias y evitar repetir directorios | Prueba de nombres y carpetas repetidas |
| Registro único y deshacer basado en tamaño | Historial numerado, escritura atómica, fecha de modificación y límites de ruta | Pruebas de segunda operación y cambios del mismo tamaño |
| Acciones recortadas y destino poco accesible | Etiquetas breves, panel con desplazamiento y destino fijo | Capturas de tres tamaños |
| Versiones distintas y recopilación de todo PySide6 | Versión común y módulos detectados por PyInstaller | Info.plist y ejecutable arm64 |

En una medición local con os.walk simulado, 50,000 nombres ya en memoria y dos buscados,
el índice completo tomó 0.376 s y 17.368 MiB de pico medidos por tracemalloc. El selectivo
tomó 0.081 s y 0.003 MiB. Es una medición del índice, excluye lectura del disco y copias.

## Sistema visual

La bandeja metálica y el naranja #FF8A3D identifican a Archiva. Fondo #171210,
texto #F7F2EC, secundario #DECFC1. Las superficies de lectura se adaptan al tema.
La estructura y los diálogos conservan el acabado oscuro. En claro se usa #FFFAF5
con tinta #251F1A. Cada estado conserva texto además de color. Montserrat da
jerarquía al título de 34 px, texto de 13 px y etiquetas de 10.5 a 12 px.
Botones monoespaciados, acciones de 44 px y campos de 38 px. Componentes compartidos
GlassFrame, AnimatedButton, SegmentedControl, ElidedLabel y estilos QSS.
Los estados incluyen inicio, sin coincidencias, búsqueda, cancelación, error y resultado parcial.

[Inicio a 960 × 660](inicio.png) · [Oscuro a 1080 × 760](oscuro.png) · [Claro a 1180 × 880](recursos.png)

## Pruebas y límites

En macOS 27.0 arm64 con Python 3.13, Qt/PySide6 6.12.1 y PyInstaller 6.22.3
se ejecutaron pruebas con proyectos sintéticos y vistas Qt offscreen. Se verificó
la firma ad hoc de la app y la suma del DMG. El ejecutable empaquetado completó
--smoke-test sin pantalla. El entorno rechazó montar imágenes y la conexión a
servicios de Cocoa incluso con una QApplication vacía.

Antes de publicar, instalar desde Finder en otro Mac, revisar VoiceOver, Retina,
contraste y movimiento reducido, comprobar volúmenes externos y probar proyectos reales
de los tres editores duplicados en un disco temporal. Falta probar Intel, Windows,
GitHub Actions y el canal real. La tabla aún crea celdas en el hilo gráfico. Para
catálogos masivos conviene medir QAbstractTableModel. La cancelación se limita al
análisis y puede esperar al final del parseo. La copia no se interrumpe desde la UI.
No hay garantía de recuperación frente a desconexiones, ediciones con metadatos
idénticos o cortes de energía. No emplear Mover como única estrategia de respaldo.
