# Componentes de terceros

MIT se aplica al código propio de Archiva. Cada componente conserva su licencia.
El paquete usa bibliotecas dinámicas. No se restringe la sustitución o depuración de
esas bibliotecas permitida por sus licencias.

- Montserrat de sus autores, SIL OFL 1.1 incluida en organizador/assets/fonts/OFL.txt.
- Qt, PySide6 y Shiboken de The Qt Company. Consultar las licencias de los módulos
  y complementos redistribuidos. [LGPL v3](https://www.gnu.org/licenses/lgpl-3.0.html),
  [GPL v3](https://www.gnu.org/licenses/gpl-3.0.html), [fuentes de Qt](https://download.qt.io/archive/qt/),
  [fuentes de Qt for Python](https://code.qt.io/cgit/pyside/pyside-setup.git/).
- [Python](https://docs.python.org/3/license.html), licencia PSF y avisos de la biblioteca estándar.
- [PyObjC](https://github.com/ronaldoussoren/pyobjc), MIT.
- [PyInstaller](https://pyinstaller.org/en/stable/license.html), GPL con excepción para el cargador.
- Pillow es auxiliar de compilación si falla iconutil.

Antes de redistribuir binarios, comprobar los componentes efectivamente incluidos,
adjuntar sus avisos y textos completos y ofrecer las fuentes correspondientes de
las bibliotecas LGPL en la misma versión que el binario.

## Zstandard 1.5.7

The macOS build may include libzstd from the Python 3.14 distribution.
Source: https://github.com/facebook/zstd/tree/v1.5.7
Python installations use the zstandard package (BSD).

BSD License

Copyright (c) Meta Platforms, Inc. and affiliates. All rights reserved.

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.
* Neither the name Facebook nor the names of its contributors may be used to
  endorse or promote products derived from this software without specific
  prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
