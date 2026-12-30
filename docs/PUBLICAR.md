# Primera publicación y siguientes versiones

1. Revisa titularidad, licencia MIT del código y avisos de terceros antes de abrir el repositorio.
   Usa el ZIP de fuentes, sin archivos de clientes. Crea un repositorio vacío en GitHub.
2. Desde la carpeta descomprimida inicia Git si hace falta. Sustituye PROPIETARIO y REPO
   por los reales. Autentícate en tu equipo, sin incluir tokens en los archivos.

```sh
git init -b main
git add .
git diff --cached --stat
git commit -m "Archiva 0.9.0"
git remote add origin https://github.com/PROPIETARIO/REPO.git
git push -u origin main
git tag v0.9.0
git push origin v0.9.0
```

3. Habilita Actions y permite escritura de contenido al trabajo release.
   Los pull requests ejecutan pruebas. Una etiqueta vX.Y.Z debe coincidir con
   organizador/__init__.py. El flujo configura el canal con GITHUB_REPOSITORY,
   prueba, compila en Mac y Windows, calcula SHA-256 y prepara un borrador de Release.
   workflow_dispatch crea artefactos sin Release. Una compilación Mac corresponde
   a la arquitectura del runner. Intel requiere runner x86_64, Python y Qt compatibles.
4. Revisa el borrador. El flujo estándar genera una app Mac con firma ad hoc.
   Para distribución pública sustituye ese DMG por la versión firmada y notarizada,
   regenera SHA256SUMS.txt y completa avisos y fuentes de terceros. Verifica en una
   segunda Mac antes de pulsar Publish release. El borrador evita publicar binarios
   sin revisión. Las actualizaciones solo ven versiones públicas estables.
5. Para la siguiente entrega modifica __version__ y CHANGELOG.md, confirma los cambios
   y envía la nueva etiqueta. No recicles una etiqueta ya publicada.

## Developer ID

El [Apple Developer Program](https://developer.apple.com/help/account/membership/program-enrollment/)
cuesta 99 USD anuales o equivalente local donde proceda. Se necesita certificado
Developer ID Application con clave privada en el llavero, herramientas de Xcode
y un perfil notarytool válido. Configúralos en tu Mac. No compartas claves por chat.
Consulta la [guía de Apple](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution).
Para compilar localmente con avisos, define REPOSITORY en organizador/updates.py
como propietario/repositorio antes de compilar. Después ejecuta en el entorno preparado:

```sh
xcrun notarytool store-credentials Archiva
export ARCHIVA_IDENTITY='Developer ID Application: NOMBRE (TEAMID)'
export NOTARY_PROFILE='Archiva'
bash packaging/build_mac.sh
xcrun stapler validate dist/Archiva.dmg
```

El script pasa la identidad a PyInstaller, firma el DMG y solicita notarización
solo al definir el perfil. Esta ruta requiere validación con credenciales reales.

## Usuario final

En Ayuda elige Buscar actualizaciones o activa Avisar al iniciar. Al aceptar
el aviso se abre la versión correspondiente en GitHub. Descarga el instalador
de tu arquitectura, cierra Archiva y reemplaza la app en Aplicaciones. No se
ejecutan descargas silenciosas. La compilación local entregada no tiene canal asociado.
