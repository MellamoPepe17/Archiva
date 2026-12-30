# Archiva

Reúne el proyecto de edición y los recursos que necesita en una carpeta ordenada.
Funciona con DaVinci Resolve, Premiere Pro y After Effects. La versión 0.10.6 está en pruebas.

![Vista previa de Archiva con recursos de ejemplo](docs/recursos.png)

## Descargas de la versión 0.10.6

[Ver descargas en GitHub](https://github.com/MellamoPepe17/Archiva/releases/tag/v0.10.6)

### Windows 10 y 11 de 64 bits

Extrae **Archiva-0.10.6-Windows-x64.zip** y abre **Instalar.cmd** con conexión a internet.
El asistente ofrece instalar Python 3.13 si hace falta, descarga las dependencias y genera
**Archiva/Archiva.exe**. Conserva toda la carpeta Archiva para usar la aplicación.
Esta edición está pendiente de verificación en Windows. El sistema controla el difuminado.

### Mac con Apple Silicon y macOS 14.4 o posterior

Descomprime **Archiva-0.10.6-Mac.zip** y arrastra Archiva a Aplicaciones.
Esta edición tiene firma ad hoc. Si macOS impide abrirla, usa la ejecución
desde el código fuente o una versión notarizada. No desactives Gatekeeper.

## Personalización

En Configuración → Apariencia → Color de acento, arrastra el marcador sobre la rueda,
ajusta el brillo o escribe seis dígitos HEX y pulsa Intro. Original recupera #FF8A3D.
El color se guarda automáticamente y se aplica a la marca, las carpetas y su iluminación.

## Liquid Glass

En Configuración → Apariencia selecciona Liquid Glass y ajusta por separado la opacidad y el difuminado del fondo. El difuminado comienza en 40 % y combina materiales nativos de macOS.
La barra lateral y los diálogos usan NSGlassEffectView si está disponible. Los
controles Qt tienen acabados translúcidos y la tabla conserva un fondo de lectura.
En sistemas anteriores se utiliza NSVisualEffectView. El modo opaco y la preferencia
de macOS Reducir transparencia permiten mantener fondos sólidos. La intensidad visual
varía según las ventanas y colores que haya detrás de Archiva.

## DaVinci Resolve

Al organizar, Archiva actualiza automáticamente las rutas de los clips compatibles
del Media Pool y de las líneas de tiempo. Importa en Resolve el .drp de 001 Proyecto.
Si el proyecto ya estaba importado en la biblioteca de Resolve, esa entrada anterior
no cambia. Importa la nueva copia con un nombre distinto.

Para corregir una entrega anterior, abre su .drp en Archiva, añade las carpetas donde
se encuentran los medios y pulsa **Analizar**. Revisa los faltantes y pulsa **Reparar enlaces**.
Junto al proyecto aparecerá una copia con el sufijo **— Enlazado.drp**. No se
duplican los vídeos. Cuando el archivo está en 001 Proyecto, Archiva busca también
la estructura organizada junto a esa carpeta. Comprueba las rutas antes de importar.

Las rutas son absolutas. Si cambia el nombre del volumen o se traslada la entrega,
repite la reparación. Evita archivos homónimos y comprueba los clips en el editor.
La lectura de registros comprimidos se limita a variantes reconocidas. Fuentes,
plugins, proxies, secuencias de imágenes, Fusion y materiales sin ruta independiente
pueden necesitar revisión. Conserva los originales hasta comprobar la reproducción.

## Primera sesión

1. Exporta un .drp o elige un .prproj, .aepx o .aep. Trabaja sobre una copia de seguridad.
2. Arrastra el archivo a la bandeja. Revisa las carpetas de búsqueda, que inicialmente
   incluyen Escritorio y Descargas. Quita las que no quieras consultar.
3. Pulsa **Analizar**. Usa **Por revisar** para ver faltantes y coincidencias ambiguas.
   El buscador filtra la vista. Se procesan todos los recursos localizados.
4. Elige destino y pulsa **Copiar**. Deja sin marcar el envío del original a la papelera.
5. Abre la copia de 001 Proyecto en tu editor. Comprueba secuencias, audio y vínculos
   antes de dar por bueno el respaldo. Revisa el registro de la operación.

El reenlace de Premiere, DaVinci y AEPX es de mejor esfuerzo. Los AEP binarios se
copian sin modificar y requieren reenlace manual. No se recopilan plugins ni fuentes
del sistema que no aparezcan como archivos. Un nombre coincidente no garantiza contenido idéntico.
Usa solo proyectos y registros propios de confianza. Mover retira archivos que
otros proyectos podrían compartir. Deshacer mediante la [CLI](docs/CLI.md) depende del
registro correspondiente y de que las copias sigan intactas. La papelera se restaura por separado.

En Ajustes puedes elegir cristal u opacidad, iluminación, movimiento reducido,
carpetas, resolución de ambigüedades y confirmaciones. En Mac usa ⌘O para abrir,
⌘F para buscar, ⌘Intro para analizar, Esc para cancelar el análisis y ⌘, para ajustes.

## Ejecutar y compilar

Usa Python 3.13 en un entorno virtual. En Windows activa .venv con Scripts/activate
y ejecuta packaging/build_windows.bat para generar la carpeta portable.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-build.txt
python archiva.py
python -m unittest discover -s tests -v
bash packaging/build_mac.sh
```

Salidas de Mac en dist/Archiva.app y dist/Archiva.dmg. Para la interfaz basta
requirements.txt. El lector de Media Pool necesita Zstandard. Tkinter sigue disponible
como interfaz básica desde el código.

[Auditoría y pruebas](docs/AUDITORIA.md) · [Publicación y actualizaciones](docs/PUBLICAR.md) ·
[Colaborar](CONTRIBUTING.md) · [Privacidad](PRIVACY.md) · [Cambios](CHANGELOG.md) ·
[MIT](LICENSE) · [Terceros](THIRD_PARTY.md)
