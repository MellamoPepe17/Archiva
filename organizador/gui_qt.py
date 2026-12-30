"""Archiva · interfaz de escritorio, bandeja de proyecto y panel de recursos."""
from __future__ import annotations

import faulthandler
import math
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QObject, QPointF, QPropertyAnimation,
                            QRectF, QSize, Qt, QThread, QTimer, QUrl,
                            QVariantAnimation, Signal, Property)
from PySide6.QtGui import (QBrush, QColor, QDesktopServices, QFont,
                           QFontDatabase, QFontMetrics, QImage,
                           QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox,
                               QDialog,
                               QFileDialog, QFrame,
                               QGraphicsDropShadowEffect,
                               QGraphicsOpacityEffect, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox,
                               QProgressBar, QPushButton, QRadioButton,
                               QScrollArea, QSizePolicy, QSlider,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from . import native_glass, macos_style
from .accent import AccentPicker
from .app_settings import AppSettings, SettingsStore
from .service import analyze, organize, summary, review_snapshot, repair_drp

from . import __version__ as VERSION, updates
from threading import Event
from time import monotonic
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import QMenu
APP_NAME = "Archiva"
GLASS_MAIN_RADIUS = 32
GLASS_PANEL_RADIUS = 24
GLASS_CARD_RADIUS = 19
PILL_RADIUS = 22
PROJECT_EXTENSIONS = {".drp", ".prproj", ".aep", ".aepx"}

# Paleta
BG = "#171210"
PANEL = "rgba(255,255,255,18)"
PANEL_2 = "rgba(255,255,255,26)"
BORDER = "rgba(255,255,255,44)"
TEXT = "#f7f2ec"
MUTED = "#decfc1"
ORANGE = "#ff8a3d"
ORANGE_DARK = "#e56f22"
GREEN = "#3ddc84"
RED = "#ff5f57"
AMBER = "#ffb02e"

CATEGORY_LABELS = {
    "video": "Video", "audio": "Audio", "imagenes": "Imagen",
    "graficos": "Gráficos", "fx": "FX", "fuentes_luts": "Fuentes / LUTs",
    "entregables": "Entregable", "otros": "Otro", "proyecto": "Proyecto",
}
STATUS_STYLE = {
    "encontrado": (GREEN, "encontrado"),
    "localizado": (GREEN, "localizado"),
    "faltante": (RED, "faltante"),
    "ambiguo": (AMBER, "ambiguo"),
    "copiado": (GREEN, "copiado"),
    "movido": (GREEN, "movido"),
    "ya_en_destino": (GREEN, "ya en destino"),
    "copiado_sin_retirar": (AMBER, "copiado, original sin retirar"),
    "reenlazado": (GREEN, "reenlazado"),
    "proyecto": (ORANGE, "proyecto"),
}

# Solo fuentes del sistema de cada plataforma: pedir fuentes que no existen
# (p. ej. "Inter" en macOS) genera avisos y costo de sustitución.
if sys.platform == "darwin":
    MONO = "'SF Mono',Menlo,Monaco,monospace"
    SANS = "-apple-system,'SF Pro Text','Helvetica Neue',sans-serif"
    MONO_FAMILY = "Menlo"
    SANS_FAMILY = "Helvetica Neue"
elif sys.platform.startswith("win"):
    MONO = "'Cascadia Mono',Consolas,monospace"
    SANS = "'Segoe UI',sans-serif"
    MONO_FAMILY = "Consolas"
    SANS_FAMILY = "Segoe UI"
else:
    MONO = "'DejaVu Sans Mono',monospace"
    SANS = "'DejaVu Sans',sans-serif"
    MONO_FAMILY = "DejaVu Sans Mono"
    SANS_FAMILY = "DejaVu Sans"

# Tipografía de la app: Montserrat incrustada (licencia OFL, ver
# assets/fonts/OFL.txt) para todo EXCEPTO el texto dentro de los botones,
# que conserva la monoespaciada del sistema.
APP_FONT_FAMILY = "Montserrat"
APP_FONT = f"'Montserrat',{SANS}"
_FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
_MONTSERRAT_LOADED: bool | None = None


def load_montserrat() -> bool:
    """Carga la Montserrat incrustada una sola vez (con fallback).

    Devuelve True si la familia quedó disponible. Si el archivo falta o
    Qt la rechaza, la app sigue con la sans del sistema sin romperse.
    """
    global _MONTSERRAT_LOADED
    if _MONTSERRAT_LOADED is not None:
        return _MONTSERRAT_LOADED
    if QApplication.instance() is None:
        return False
    loaded = False
    for font_file in sorted(_FONT_DIR.glob("Montserrat*.ttf")):
        font_id = QFontDatabase.addApplicationFont(str(font_file))
        if font_id >= 0 and APP_FONT_FAMILY in \
                QFontDatabase.applicationFontFamilies(font_id):
            loaded = True
    _MONTSERRAT_LOADED = loaded
    return loaded


def app_font(size: float = 13, weight: int = 400,
             letter_spacing: float = 0.0) -> QFont:
    """Montserrat (o fallback del sistema) con peso y tracking dados."""
    load_montserrat()
    font = QFontDatabase.systemFont(macos_style.SYSTEM)
    font.setPointSizeF(size)
    font.setWeight(QFont.Weight(weight))
    if letter_spacing:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,
                              letter_spacing)
    return font


def summarize_path(path: str, keep_parts: int = 3) -> str:
    """Resume una ruta larga a sus últimos componentes: …/a/b/c."""
    text = str(path).replace("\\", "/")
    parts = [part for part in text.split("/") if part]
    if len(parts) <= keep_parts:
        return text
    return "…/" + "/".join(parts[-keep_parts:])


class ElidedLabel(QLabel):
    """Etiqueta de una sola línea que se resume con elipsis.

    Nunca crece ni empuja el layout: altura fija del llamador, ancho
    ignorado en el sizeHint y texto elidido según el ancho real (se
    recalcula al redimensionar). El texto completo queda en el tooltip.
    """

    def __init__(self, text: str = "", parent=None,
                 mode=Qt.TextElideMode.ElideMiddle,
                 smart_path: bool = False):
        super().__init__(parent)
        self._full_text = ""
        self._mode = mode
        self._smart_path = smart_path
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,
                           QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)
        if text:
            self.set_full_text(text)

    @property
    def full_text(self) -> str:
        return self._full_text

    def set_full_text(self, text: str, tooltip: str | None = None) -> None:
        self._full_text = str(text)
        self.setToolTip(tooltip if tooltip is not None else self._full_text)
        self._refresh()

    # Compatibilidad: setText también guarda el texto completo.
    def setText(self, text: str) -> None:  # noqa: N802
        self.set_full_text(text)

    def _display_source(self) -> str:
        if self._smart_path and "/" in self._full_text:
            return summarize_path(self._full_text)
        return self._full_text

    def _refresh(self) -> None:
        width = max(10, self.width() - 4)
        metrics = QFontMetrics(self.font())
        elided = metrics.elidedText(self._display_source(), self._mode,
                                    width)
        QLabel.setText(self, elided)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._refresh()

    def sizeHint(self):  # noqa: N802
        hint = super().sizeHint()
        return QSize(10, hint.height())


ERROR_LOG_PATH = Path.home() / "archiva-errores.log"
INITIAL_STATUS = "Al copiar, Archiva conserva los originales y actualiza los enlaces del proyecto."


def open_path(path: str) -> bool:
    """Abre una carpeta/archivo en el explorador del sistema.

    Función de módulo (no método) para poder sustituirla en pruebas sin
    abrir nada real.
    """
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

class GlassFrame(QFrame):
    """Panel de cristal esmerilado: translúcido, borde luminoso, sombra.

    Se pinta a mano (degradado translúcido + borde con brillo superior)
    para que las manchas de luz del fondo se transparenten a través,
    como en la referencia de cristal. La sombra suave del
    panel principal se dibuja en capas dentro de sus propios márgenes,
    sin QGraphicsDropShadowEffect sobre contenedores grandes (rendimiento
    y estabilidad en macOS).
    """

    def __init__(self, radius: int = GLASS_PANEL_RADIUS, shadow: bool = False,
                 strong: bool = False, parent=None):
        super().__init__(parent)
        self.glass_radius = radius
        self._shadow = shadow
        self._strong = strong
        self._active = False
        self._native = False
        self._glass_opacity = 0.45   # 0..1 (slider de configuración)
        self._opaque_mode = False
        self._cache_key = None
        self._cache_pixmap: QPixmap | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def set_glass_active(self, active: bool) -> None:
        if active != self._active:
            self._active = active
            self.update()

    def set_native_glass(self, native: bool) -> None:
        """Con cristal nativo detrás, el relleno se aclara mucho."""
        if native != self._native:
            self._native = native
            self.update()

    def set_glass_opacity(self, opacity: float) -> None:
        """Opacidad del cristal 0..1 (vista previa en vivo del slider)."""
        opacity = max(0.0, min(1.0, float(opacity)))
        if abs(opacity - self._glass_opacity) > 0.001:
            self._glass_opacity = opacity
            self.update()

    @property
    def glass_opacity(self) -> float:
        return self._glass_opacity

    def set_opaque_mode(self, opaque: bool) -> None:
        if opaque != self._opaque_mode:
            self._opaque_mode = opaque
            self.update()

    @property
    def opaque_mode(self) -> bool:
        return self._opaque_mode

    def _alpha(self, base: int) -> int:
        # Factor con mínimo legible: a 0% el panel conserva ~30% de su
        # velo; a 100% llega al doble (casi sólido).
        factor = 0.30 + 1.70 * self._glass_opacity
        return max(0, min(255, int(base * factor)))

    def paintEvent(self, event):  # noqa: N802
        if isinstance(self.window(), MainWindow):
            return
        # El panel es estático entre cambios de estado/tamaño: se pinta
        # una vez a un QPixmap (sombra en capas incluida) y luego solo
        # se blitea. Antes se redibujaban 16 capas de sombra por frame.
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), round(dpr, 2), self._active,
               self._native, self._strong, self._shadow,
               round(self._glass_opacity, 2), self._opaque_mode)
        if key != self._cache_key or self._cache_pixmap is None:
            pixmap = QPixmap(max(1, int(self.width() * dpr)),
                             max(1, int(self.height() * dpr)))
            pixmap.setDevicePixelRatio(dpr)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint_glass(painter)
            painter.end()
            self._cache_key = key
            self._cache_pixmap = pixmap
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._cache_pixmap)
        painter.end()

    def _paint_glass(self, painter) -> None:
        inset = 16 if self._shadow else 0.5
        rect = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        if self._shadow:
            # Sombra profunda y difuminada en capas concéntricas.
            for i in range(16, 0, -1):
                alpha = int(9 * (1 - i / 17))
                shadow_rect = rect.adjusted(-i, -i + 8, i, i + 8)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(0, 0, 0, alpha))
                painter.drawRoundedRect(
                    shadow_rect, self.glass_radius + i,
                    self.glass_radius + i)
        # Relleno de cristal: claro translúcido arriba, cálido abajo.
        fill = QLinearGradient(rect.x(), rect.y(), rect.x(), rect.bottom())
        if self._opaque_mode:
            # Completamente opaca: sólido cálido, sin transparencia.
            fill.setColorAt(0.0, QColor(58, 46, 40, 255))
            fill.setColorAt(0.5, QColor(40, 32, 28, 255))
            fill.setColorAt(1.0, QColor(27, 21, 19, 255))
        elif self._native:
            # Detrás ya está el cristal real del sistema: solo un velo
            # cálido mínimo para contraste del texto.
            fill.setColorAt(0.0, QColor(255, 244, 232, self._alpha(10)))
            fill.setColorAt(0.5, QColor(30, 22, 18, self._alpha(26)))
            fill.setColorAt(1.0, QColor(16, 12, 10, self._alpha(54)))
        elif self._strong:
            fill.setColorAt(0.0, QColor(255, 244, 232, self._alpha(26)))
            fill.setColorAt(0.45, QColor(255, 255, 255, self._alpha(12)))
            fill.setColorAt(1.0, QColor(24, 18, 15, self._alpha(62)))
        else:
            fill.setColorAt(0.0, QColor(255, 244, 232, self._alpha(26)))
            fill.setColorAt(0.5, QColor(255, 255, 255, self._alpha(13)))
            fill.setColorAt(1.0, QColor(24, 18, 15, self._alpha(74)))
        if self._active:
            fill.setColorAt(0.0, QColor(255, 178, 122, 40))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, self.glass_radius, self.glass_radius)
        # Borde luminoso con brillo en el borde superior.
        border = QLinearGradient(rect.x(), rect.y(), rect.x(), rect.bottom())
        if self._active:
            border.setColorAt(0.0, QColor(255, 196, 150, 235))
            border.setColorAt(0.5, QColor(255, 138, 61, 190))
            border.setColorAt(1.0, QColor(255, 138, 61, 90))
        else:
            border.setColorAt(0.0, QColor(255, 255, 255, 118))
            border.setColorAt(0.35, QColor(255, 255, 255, 52))
            border.setColorAt(1.0, QColor(255, 255, 255, 26))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(border, 1.4 if self._active else 1.1))
        painter.drawRoundedRect(rect, self.glass_radius, self.glass_radius)
        # Destello especular superior, muy suave.
        sheen = QLinearGradient(rect.x(), rect.y(), rect.x(),
                                rect.y() + rect.height() * 0.34)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 26))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(sheen)
        path = QPainterPath()
        path.addRoundedRect(rect, self.glass_radius, self.glass_radius)
        painter.setClipPath(path)
        painter.drawRect(QRectF(rect.x(), rect.y(), rect.width(),
                                rect.height() * 0.34))


class AnimatedButton(QPushButton):
    """Botón con brillo animado al pasar el puntero (hover) y cursor pointer.

    El resaltado combina QSS :hover/:pressed con una sombra naranja cuyo
    desenfoque y opacidad se animan suavemente al entrar/salir el puntero.
    """

    def __init__(self, text: str = "", parent=None,
                 glow: QColor | None = None, glow_strength: int = 24):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._glow_strength = glow_strength
        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setOffset(0, 0)
        self._shadow.setBlurRadius(0)
        color = QColor(glow or QColor(255, 138, 61))
        color.setAlpha(0)
        self._shadow.setColor(color)
        self.setGraphicsEffect(self._shadow)
        self._hover_anim: QVariantAnimation | None = None
        self._hover_level = 0.0
        self._reduce_animations = False
        # El efecto de sombra obliga a un pase fuera de pantalla por
        # repintado; apagado en reposo no cuesta nada.
        self._shadow.setEnabled(False)

    # -- animación de brillo -------------------------------------------
    def set_reduce_animations(self, reduce: bool) -> None:
        self._reduce_animations = bool(reduce)
        if reduce:
            if self._hover_anim is not None:
                self._hover_anim.stop()
            self._apply_glow(0.0)

    def _animate_glow(self, target: float, duration: int = 180) -> None:
        if self._reduce_animations:
            # Sin glow elaborado: el QSS :hover ya resalta el botón.
            self._apply_glow(0.0)
            return
        if self._hover_anim is not None:
            self._hover_anim.stop()
        anim = QVariantAnimation(self)
        anim.setDuration(duration)
        anim.setStartValue(self._hover_level)
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(self._apply_glow)
        self._hover_anim = anim
        anim.start()

    def _apply_glow(self, value) -> None:
        self._hover_level = float(value)
        self._shadow.setEnabled(self._hover_level > 0.01)
        if self._hover_level <= 0.01:
            self._shadow.setBlurRadius(0)
            color = self._shadow.color()
            color.setAlpha(0)
            self._shadow.setColor(color)
            return
        self._shadow.setBlurRadius(self._glow_strength * self._hover_level)
        color = self._shadow.color()
        color.setAlpha(int(190 * self._hover_level))
        self._shadow.setColor(color)

    def simulate_hover(self, on: bool = True) -> None:
        """Fuerza el estado hover (para capturas y pruebas)."""
        self.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, on)
        self._apply_glow(1.0 if on else 0.0)
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()

    def enterEvent(self, event):  # noqa: N802
        if self.isEnabled():
            self._animate_glow(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self._animate_glow(0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event):  # noqa: N802
        self._animate_glow(0.55, duration=90)   # destello al presionar
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        self._animate_glow(1.0 if self.underMouse() else 0.0)
        super().mouseReleaseEvent(event)


class SegmentedControl(QWidget):
    """Control segmentado Copiar | Mover con pastilla naranja deslizante."""

    mode_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(158, 36)
        self._mode = "copy"
        self._pos = 0.0                     # 0 = Copiar, 1 = Mover
        self._anim: QPropertyAnimation | None = None
        self._reduce_animations = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(0)
        self.copy_button = QPushButton("Copiar")
        self.move_button = QPushButton("Mover")
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        for button in (self.copy_button, self.move_button):
            button.setObjectName("segment")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self._group.addButton(button)
            layout.addWidget(button, stretch=1)
        self.copy_button.setChecked(True)
        self.copy_button.clicked.connect(lambda: self.set_mode("copy"))
        self.move_button.clicked.connect(lambda: self.set_mode("move"))

    # -- propiedad animable de la pastilla ------------------------------
    def _get_pos(self) -> float:
        return self._pos

    def _set_pos(self, value: float) -> None:
        self._pos = float(value)
        self.update()

    pill_pos = Property(float, _get_pos, _set_pos)

    @property
    def mode(self) -> str:
        return self._mode

    def set_reduce_animations(self, reduce: bool) -> None:
        self._reduce_animations = bool(reduce)

    def set_mode(self, mode: str, animate: bool = True) -> None:
        if mode not in ("copy", "move"):
            raise ValueError(f"Modo no válido: {mode!r}")
        changed = mode != self._mode
        self._mode = mode
        (self.copy_button if mode == "copy"
         else self.move_button).setChecked(True)
        target = 0.0 if mode == "copy" else 1.0
        if animate and not self._reduce_animations:
            if self._anim is not None:
                self._anim.stop()
            self._anim = QPropertyAnimation(self, b"pill_pos", self)
            self._anim.setDuration(280)
            self._anim.setStartValue(self._pos)
            self._anim.setEndValue(target)
            self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._anim.start()
        else:
            self._set_pos(target)
        if changed:
            self.mode_changed.emit(mode)

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        light = getattr(self.window(), "_light", False)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e8e8ed" if light else "#38383b"))
        painter.drawRoundedRect(rect, 9, 9)
        width = (rect.width() - 6) / 2
        painter.setBrush(QColor("#ffffff" if light else "#626265"))
        painter.setPen(QPen(QColor(0, 0, 0, 24), 1))
        painter.drawRoundedRect(QRectF(3 + self._pos * width, 3, width, rect.height()-6), 7, 7)
        painter.end()


class BackgroundWidget(QWidget):
    """Fondo tras el cristal.

    Dos modos:
    - Cristal nativo (macOS/Windows): casi transparente, solo un velo
      cálido cacheado para que el texto se lea sobre lo que haya
      detrás de la ventana (Liquid Glass / Acrylic del sistema).
    - Cristal pintado (fallback): fondo cálido desenfocado con manchas
      de luz, pre-renderizado en QPixmap por fase cuantizada del
      respiro. Antes cada tick de la animación redibujaba 6 degradados
      de pantalla completa (y con él, todos los hijos translúcidos):
      era el costo principal de las animaciones lentas en la Mac.

    El respiro corre a ~30 fps con QTimer y se pausa cuando la ventana
    no está activa/visible (set_ambient_active).
    """

    BREATH_MS = 4200
    TICK_MS = 33                 # ~30 fps: suficiente para un respiro
    PHASE_STEPS = 16             # fases cacheadas del fondo pintado

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._glow_phase = 0.0
        self._elapsed_ms = 0
        self._native = False
        self._opaque_mode = False
        self._glass_opacity = 0.45
        self._reduce_animations = False
        self._cache: dict = {}
        self._timer = QTimer(self)
        self._timer.setInterval(self.TICK_MS)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    # -- respiro ---------------------------------------------------------
    def _tick(self) -> None:
        self._elapsed_ms = (self._elapsed_ms + self.TICK_MS) % self.BREATH_MS
        # Seno suave 0→1→0, como el InOutSine anterior.
        self._glow_phase = 0.5 - 0.5 * math.cos(
            2 * math.pi * self._elapsed_ms / self.BREATH_MS)
        self.update()

    def set_reduce_animations(self, reduce: bool) -> None:
        self._reduce_animations = bool(reduce)
        if reduce:
            self._timer.stop()
            self._glow_phase = 0.35
            self.update()

    @property
    def reduce_animations(self) -> bool:
        return self._reduce_animations

    def set_ambient_active(self, active: bool) -> None:
        """Pausa/reanuda el respiro (ventana inactiva, oculta, minimizada)."""
        if self._reduce_animations:
            self._timer.stop()
            return
        if active and not self._timer.isActive():
            self._timer.start()
        elif not active and self._timer.isActive():
            self._timer.stop()

    @property
    def ambient_active(self) -> bool:
        return self._timer.isActive()

    def set_native_glass(self, native: bool) -> None:
        if native != self._native:
            self._native = native
            self._cache.clear()
            self.update()

    def set_opaque_mode(self, opaque: bool) -> None:
        if opaque != self._opaque_mode:
            self._opaque_mode = opaque
            self._cache.clear()
            self.update()

    @property
    def opaque_mode(self) -> bool:
        return self._opaque_mode

    def set_glass_opacity(self, opacity: float) -> None:
        opacity = max(0.0, min(1.0, float(opacity)))
        if abs(opacity - self._glass_opacity) > 0.001:
            self._glass_opacity = opacity
            self._cache.clear()
            self.update()

    @property
    def glass_opacity(self) -> float:
        return self._glass_opacity

    def veil_alpha(self) -> int:
        """Alfa del velo sobre cristal nativo según el slider.

        Mínimo legible: ni a 0% baja de ~28/255, para que el texto se
        lea sobre fondos claros; a 100% llega a 215 (casi sólido).
        """
        return int(28 + (215 - 28) * self._glass_opacity)

    def _get_glow_phase(self) -> float:
        return self._glow_phase

    def _set_glow_phase(self, value: float) -> None:
        self._glow_phase = float(value)
        self.update()

    glow_phase = Property(float, _get_glow_phase, _set_glow_phase)

    # -- dibujo ----------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        light = getattr(self.window(), "_light", False)
        tint = QColor("#eff0f3" if light else "#252527")
        surface = QColor("#ffffff" if light else "#1c1c1e")
        if not self._opaque_mode and getattr(self.window(), "_archiva_panels", None):
            # AppKit pinta ambos contornos, incluyendo el área del título.
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        else:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if not self._opaque_mode and self._native:
                surface.setAlpha(int(20 + 230 * self._glass_opacity))
                tint.setAlpha(int(self._glass_opacity ** 2.2 * 210))
            painter.setPen(QPen(QColor(0,0,0,48) if light else QColor(255,255,255,60), 1))
            for x, w, color in ((0,324,tint), (330,self.width()-330,surface)):
                painter.setBrush(color)
                painter.drawRoundedRect(QRectF(x+.5, .5, w-1, self.height()-1),18,18)
        painter.end()

    def _background_pixmap(self) -> QPixmap:
        dpr = self.devicePixelRatioF()
        if self._opaque_mode:
            key = ("opaque", self.width(), self.height(), round(dpr, 2))
            phase = 0.35
        elif self._native:
            key = ("native", self.width(), self.height(), round(dpr, 2),
                   round(self._glass_opacity, 2))
            phase = 0.0
        else:
            step = round(self._glow_phase * (self.PHASE_STEPS - 1))
            key = ("painted", self.width(), self.height(),
                   round(dpr, 2), step)
            phase = step / (self.PHASE_STEPS - 1)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        pixmap = QPixmap(max(1, int(self.width() * dpr)),
                         max(1, int(self.height() * dpr)))
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._opaque_mode:
            self._paint_warm_background(painter, phase)
        elif self._native:
            self._paint_native_veil(painter)
        else:
            self._paint_warm_background(painter, phase)
        painter.end()
        if len(self._cache) > self.PHASE_STEPS + 4:
            self._cache.clear()
        self._cache[key] = pixmap
        return pixmap

    def _paint_native_veil(self, painter) -> None:
        """Velo cálido translúcido sobre el cristal real del sistema."""
        rect = QRectF(self.rect())
        base = self.veil_alpha()
        veil = QLinearGradient(0, 0, rect.width() * 0.7, rect.height())
        veil.setColorAt(0.0, QColor(46, 32, 24, base))
        veil.setColorAt(0.45, QColor(26, 19, 16, int(base * 0.88)))
        veil.setColorAt(1.0, QColor(14, 11, 10, min(255, int(base * 1.15))))
        painter.fillRect(rect, veil)
        glow = QRadialGradient(rect.width() * 0.82, rect.height() * 0.08,
                               rect.width() * 0.5)
        glow.setColorAt(0.0, QColor(255, 138, 61, 52))
        glow.setColorAt(1.0, QColor(255, 138, 61, 0))
        painter.fillRect(rect, glow)

    def _paint_warm_background(self, painter, phase: float) -> None:
        rect = QRectF(self.rect())
        w, h = rect.width(), rect.height()
        base = QLinearGradient(0, 0, w * 0.7, h)
        base.setColorAt(0.0, QColor("#33231a"))
        base.setColorAt(0.45, QColor("#1d1613"))
        base.setColorAt(1.0, QColor("#120e0d"))
        painter.fillRect(rect, base)
        blobs = [
            (0.82, 0.10, 0.52, (255, 122, 45), 146),
            (0.16, 0.34, 0.44, (255, 138, 61), 112),
            (0.55, 0.92, 0.55, (214, 96, 38), 66),
            (0.04, 0.02, 0.34, (255, 214, 170), 44),
            (0.96, 0.72, 0.36, (255, 170, 96), 52),
        ]
        for cx, cy, radius, (r, g, b), alpha in blobs:
            glow = QRadialGradient(w * cx, h * cy,
                                   w * radius * (1.0 + 0.05 * phase))
            glow.setColorAt(0.0, QColor(r, g, b,
                                        int(alpha * (0.88 + 0.18 * phase))))
            glow.setColorAt(0.42, QColor(r, g, b, int(alpha * 0.42)))
            glow.setColorAt(0.75, QColor(r, g, b, int(alpha * 0.12)))
            glow.setColorAt(1.0, QColor(r, g, b, 0))
            painter.fillRect(rect, glow)
        vignette = QRadialGradient(w * 0.5, h * 0.46, w * 0.78)
        vignette.setColorAt(0.62, QColor(0, 0, 0, 0))
        vignette.setColorAt(1.0, QColor(0, 0, 0, 96))
        painter.fillRect(rect, vignette)

    def mousePressEvent(self, event):  # noqa: N802
        # Arrastrar la ventana desde el fondo (titlebar transparente).
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
        super().mousePressEvent(event)


class BadgeButton(AnimatedButton):
    """Botón cuadrado hundido de la fila inferior de la bandeja.

    Dibuja su propio icono (Pr / Ae / DaVinci / carpeta) con QPainter,
    sin assets externos, y conserva el brillo hover de AnimatedButton.
    """

    def __init__(self, kind: str, tooltip: str, parent=None):
        super().__init__("", parent, glow=QColor(255, 138, 61),
                         glow_strength=16)
        self.kind = kind
        self.setFixedSize(50, 62)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        hover = self.underMouse() and self.isEnabled()
        pressed = self.isDown()
        accent = self.parentWidget().accent
        grad = QLinearGradient(0, 1, 0, rect.bottom())
        grad.setColorAt(0, QColor("#24252b" if pressed else "#505158"))
        grad.setColorAt(1, QColor("#414249" if pressed else "#393a40"))
        painter.setBrush(grad)
        edge = QLinearGradient(0, 0, 0, 20)
        edge.setColorAt(0, QColor(255, 255, 255, 92))
        edge.setColorAt(1, QColor(0, 0, 0, 20))
        painter.setPen(QPen(QBrush(accent if hover else edge), 1))
        painter.drawRoundedRect(rect, 11, 11)
        painter.translate(rect.center().x(), rect.center().y() + int(pressed))
        painter.scale(.74, .74)
        icon = QRectF(-13, -13, 26, 26)
        if self.kind in ("pr", "ae"):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#06065e" if self.kind == "pr"
                                    else "#100861"))
            painter.drawRoundedRect(icon, 6, 6)
            painter.setPen(QColor("#a9a8ff" if self.kind == "pr"
                                  else "#b3b1ff"))
            painter.setFont(QFont(SANS_FAMILY, 11, QFont.Weight.Bold))
            painter.drawText(icon, Qt.AlignmentFlag.AlignCenter,
                             "Pr" if self.kind == "pr" else "Ae")
        elif self.kind == "davinci":
            rim = QLinearGradient(-10, -10, 10, 10)
            for pos, color in ((0, "#40e7ed"), (.5, "#a6a1ee"), (1, "#ff664b")):
                rim.setColorAt(pos, QColor(color))
            painter.setBrush(QColor("#222936"))
            painter.setPen(QPen(QBrush(rim), 1))
            painter.drawRoundedRect(icon, 6, 6)
            painter.setPen(Qt.PenStyle.NoPen)
            for color in ("#15d8ff", "#ff5342", "#ffe534"):
                petal = QPainterPath()
                petal.moveTo(0, 0)
                petal.cubicTo(-12, -12, 12, -12, 0, 0)
                tint = QLinearGradient(0, -9, 0, 0)
                tint.setColorAt(0, QColor(color))
                tint.setColorAt(1, QColor("#ffefdc"))
                painter.fillPath(petal, tint)
                painter.rotate(120)
        else:  # carpeta
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#e8eaed"), 1.8,
                                Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap,
                                Qt.PenJoinStyle.RoundJoin))
            path = QPainterPath()
            x, y = icon.x() + 2, icon.y() + 6
            path.moveTo(x, y + 14)
            path.lineTo(x, y + 2)
            path.lineTo(x + 7, y + 2)
            path.lineTo(x + 10, y + 5)
            path.lineTo(x + 22, y + 5)
            path.lineTo(x + 22, y + 14)
            path.closeSubpath()
            painter.drawPath(path)
        painter.end()


class CabinetWidget(QWidget):
    """Bandeja/archivador skeuomórfico animado (v0.4).

    Forma inspirada en la referencia original, todo dibujado con QPainter:
    cuerpo de metal gris oscuro texturizado con bisel, panel superior
    hundido con texto dinámico monoespaciado, cajón entreabierto del que
    asoman carpetas naranjas brillantes con resplandor cálido, frente del
    cajón con portaetiqueta naranja luminoso y lengüeta, y fila inferior
    integrada de botones Pr / Ae / DaVinci / carpeta.

    Máquina de estados de la apertura (`apertura` 0..1):
      base       0.00  cerrada, esperando proyecto
      hover      0.40  el cursor está encima: se entreabre invitando
      drag       0.75  arrastrando un proyecto encima: se abre más
      cargado    1.00  proyecto cargado, abierto del todo
      celebrando 1.00→0.12  ORDENADO ✓ y cierre suave al terminar
    Prioridad: celebrando > drag > cargado > hover > base. El hover no
    interrumpe la celebración ni cierra un proyecto cargado.
    """

    APERTURA_BASE = 0.0
    APERTURA_HOVER = 0.40
    APERTURA_DRAG = 0.75
    APERTURA_CARGADO = 1.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(280, 366)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Arrastra tu proyecto aquí o haz clic para elegirlo")
        self._apertura = 0.0
        self._active = False        # borde de la zona activo (drag/cargado)
        self._hover = False
        self._drag = False
        self._loaded = False
        self._ordenado = False
        self._celebrating = False
        self._project_name = ""
        self._anim: QPropertyAnimation | None = None
        # Luz volumétrica: respiro lento que modula haz y glow, y polvo
        # determinista flotando en el haz. La animación repinta solo esta
        # bandeja (280x366), nunca toda la ventana.
        self._respiro = 0.0
        # Respiro a ~30 fps con QTimer (antes: animación al refresco de
        # pantalla repintando la bandeja ~60 veces por segundo) y
        # pausable cuando la ventana no está activa.
        self._breath_ms = 0
        self._breath_timer = QTimer(self)
        self._breath_timer.setInterval(33)
        self._breath_timer.timeout.connect(self._tick_breath)
        self._breath_timer.start()
        self._dust = [
            ((i * 0.618) % 1.0, (i * 0.381) % 1.0,
             0.8 + (i % 3) * 0.55, i * 1.37)
            for i in range(26)]
        # Fundido del texto del panel al cambiar de estado (sin saltos).
        self._panel_shown = "LISTO PARA RECIBIR"
        self._panel_pending: str | None = None
        self._panel_alpha = 1.0
        self._panel_anim: QVariantAnimation | None = None
        self.accent = QColor(ORANGE)
        self._light_cache: dict = {}
        self._light_intensity = 1.0     # 0..1.5 (configuración)
        self._reduce_animations = False
        load_montserrat()

        # Fila inferior integrada de botones (sobre la bandeja dibujada).
        layout = QVBoxLayout(self)
        layout.setContentsMargins(35, 0, 30, 25)
        layout.setSpacing(0)
        layout.addStretch(1)
        row = QHBoxLayout()
        row.setSpacing(5)
        self.badge_buttons: list[BadgeButton] = []
        for kind, tip in (
                ("pr", "Premiere Pro (.prproj)"),
                ("ae", "After Effects (.aep / .aepx)"),
                ("davinci", "DaVinci Resolve (.drp)"),
                ("carpeta", "Carpeta organizada")):
            button = BadgeButton(kind, tip)
            self.badge_buttons.append(button)
            row.addWidget(button)
        layout.addLayout(row)

    # -- propiedad animable ---------------------------------------------
    def _get_apertura(self) -> float:
        return self._apertura

    def _set_apertura(self, value: float) -> None:
        # Se permite un leve sobrepaso (>1) para el rebote OutBack al abrir.
        self._apertura = max(-0.05, min(1.12, float(value)))
        self.update()

    apertura = Property(float, _get_apertura, _set_apertura)

    def _get_respiro(self) -> float:
        return self._respiro

    def _set_respiro(self, value: float) -> None:
        self._respiro = float(value)
        self.update()

    respiro = Property(float, _get_respiro, _set_respiro)

    def _tick_breath(self) -> None:
        self._breath_ms = (self._breath_ms + 33) % 3600
        self._respiro = 0.5 - 0.5 * math.cos(
            2 * math.pi * self._breath_ms / 3600)
        self.update()

    def set_ambient_active(self, active: bool) -> None:
        if self._reduce_animations:
            self._breath_timer.stop()
            return
        if active and not self._breath_timer.isActive():
            self._breath_timer.start()
        elif not active and self._breath_timer.isActive():
            self._breath_timer.stop()

    def set_light_intensity(self, factor: float) -> None:
        """Intensidad de la luz 0..1.5, aplicada en vivo."""
        factor = max(0.0, min(1.5, float(factor)))
        if abs(factor - self._light_intensity) > 0.001:
            self._light_intensity = factor
            self._light_cache.clear()
            self.update()

    @property
    def light_intensity(self) -> float:
        return self._light_intensity

    def set_reduce_animations(self, reduce: bool) -> None:
        self._reduce_animations = bool(reduce)
        if reduce:
            self._breath_timer.stop()
            self._respiro = 0.35
            if self._anim is not None:
                self._anim.stop()
            self._apertura = self.target_apertura()
            self._panel_shown = self.panel_text
            self._panel_pending = None
            self._panel_alpha = 1.0
            self.update()

    @property
    def reduce_animations(self) -> bool:
        return self._reduce_animations

    @property
    def ambient_active(self) -> bool:
        return self._breath_timer.isActive()

    def animate_to(self, target: float, duration: int = 520,
                   easing=QEasingCurve.Type.OutCubic):
        if self._reduce_animations:
            # Estado claro sin transición: salta directo al destino.
            if self._anim is not None:
                self._anim.stop()
            self._apertura = max(-0.05, min(1.12, float(target)))
            self.update()
            return None
        if self._anim is not None:
            self._anim.stop()
        anim = QPropertyAnimation(self, b"apertura", self)
        anim.setDuration(duration)
        anim.setStartValue(self._apertura)
        anim.setEndValue(target)
        if easing == QEasingCurve.Type.OutBack:
            curve = QEasingCurve(QEasingCurve.Type.OutBack)
            curve.setOvershoot(1.15)   # micro-rebote al asentar
            anim.setEasingCurve(curve)
        else:
            anim.setEasingCurve(easing)
        self._anim = anim
        anim.start()
        return anim

    # -- máquina de estados ----------------------------------------------
    @property
    def estado(self) -> str:
        if self._celebrating:
            return "celebrando"
        if self._drag:
            return "drag"
        if self._loaded:
            return "cargado"
        if self._hover:
            return "hover"
        return "base"

    def target_apertura(self) -> float:
        return {
            "base": self.APERTURA_BASE,
            "hover": self.APERTURA_HOVER,
            "drag": self.APERTURA_DRAG,
            "cargado": self.APERTURA_CARGADO,
            "celebrando": self.APERTURA_CARGADO,
        }[self.estado]

    @property
    def panel_text(self) -> str:
        estado = self.estado
        if estado == "celebrando":
            return "ORDENADO ✓"
        if estado == "drag":
            return "SUELTA PARA CARGAR"
        if estado == "cargado":
            name = Path(self._project_name).stem if self._project_name else ""
            return name.upper() if name else "PROYECTO CARGADO"
        if estado == "hover":
            return "SUÉLTALO AQUÍ"
        return "LISTO PARA RECIBIR"

    def _refresh(self, duration: int = 300,
                 easing=QEasingCurve.Type.OutCubic) -> None:
        """Anima hacia la apertura del estado actual (salvo celebrando)."""
        if self._celebrating:
            self.update()
            return
        self.animate_to(self.target_apertura(), duration=duration,
                        easing=easing)

    def hover_enter(self) -> None:
        """Cursor encima: se entreabre indicando que puede recibir."""
        self._hover = True
        if self._celebrating or self._drag:
            self.update()           # solo más brillo, sin pelear animación
            return
        if self._loaded:
            self.update()           # ya abierto; el glow sube con _hover
            return
        self.animate_to(self.APERTURA_HOVER, duration=280,
                        easing=QEasingCurve.Type.OutBack)
        self.update()

    def hover_leave(self) -> None:
        """Cursor fuera: vuelve a cerrada (o a abierto si hay proyecto)."""
        self._hover = False
        if self._celebrating or self._drag:
            self.update()
            return
        self._refresh(duration=300, easing=QEasingCurve.Type.InOutCubic)
        self.update()

    def drag_enter(self) -> None:
        """Arrastrando un proyecto encima: se abre más que en hover."""
        self._drag = True
        if not self._celebrating:
            self.animate_to(self.APERTURA_DRAG, duration=300,
                            easing=QEasingCurve.Type.OutCubic)
        self.update()

    def drag_leave(self) -> None:
        self._drag = False
        self._refresh(duration=320)
        self.update()

    # Alias con los nombres de v0.3 (compatibilidad).
    def peek(self) -> None:
        self.drag_enter()

    def settle(self) -> None:
        self.drag_leave()

    def open_drawer(self) -> None:
        """Secuencia vistosa al cargar proyecto: cierra y abre suave."""
        self._ordenado = False
        self._celebrating = False
        self._drag = False
        if self._reduce_animations:
            self._apertura = self.APERTURA_CARGADO
            self.update()
            return
        if self._anim is not None:
            self._anim.stop()
        close = QPropertyAnimation(self, b"apertura", self)
        close.setDuration(150)
        close.setStartValue(self._apertura)
        close.setEndValue(0.08)
        close.setEasingCurve(QEasingCurve.Type.InCubic)
        self._anim = close
        close.finished.connect(self._reopen_drawer)
        close.start()
        self.update()

    def _reopen_drawer(self) -> None:
        self.animate_to(self.APERTURA_CARGADO, duration=560,
                        easing=QEasingCurve.Type.OutBack)

    def close_drawer(self) -> None:
        self.animate_to(self.APERTURA_BASE, duration=420,
                        easing=QEasingCurve.Type.InOutCubic)

    def celebrate(self) -> None:
        """Al terminar de organizar: destello, ORDENADO y cierre suave."""
        self._celebrating = True
        self._ordenado = True
        self._drag = False
        self.animate_to(self.APERTURA_CARGADO, duration=260,
                        easing=QEasingCurve.Type.OutCubic)
        self.update()
        # Receptor con contexto (self): si el widget muere antes, el
        # temporizador se cancela solo en vez de llamar a un objeto muerto.
        QTimer.singleShot(60 if self._reduce_animations else 650,
                          self, self._close_after_celebrate)

    def _close_after_celebrate(self) -> None:
        self.animate_to(0.12, duration=620,
                        easing=QEasingCurve.Type.InOutCubic)

    def reset(self) -> None:
        """Estado inicial: cerrada, sin proyecto y texto de invitación."""
        self._hover = False
        self._drag = False
        self._loaded = False
        self._ordenado = False
        self._celebrating = False
        self._project_name = ""
        self.animate_to(self.APERTURA_BASE, duration=420,
                        easing=QEasingCurve.Type.InOutCubic)
        self.update()

    def simulate_hover(self, on: bool = True) -> None:
        """Fuerza el estado hover ya asentado (capturas y pruebas)."""
        self._hover = on
        if not self._celebrating and not self._drag:
            self._apertura = self.target_apertura()
        self.update()

    def set_active(self, active: bool) -> None:
        self._active = active
        self.update()

    def set_loaded(self, loaded: bool, project_name: str = "") -> None:
        self._loaded = loaded
        if loaded:
            if project_name:
                self._project_name = project_name
        else:
            self._ordenado = False
            self._project_name = ""
        self.update()

    # -- dibujo ----------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        a = max(0.0, min(1.0, self._apertura))
        # Intensidad de brillo: apertura + empujón de hover/drag/activo.
        glow_level = a
        if self._hover:
            glow_level += 0.35
        if self._drag or self._active:
            glow_level += 0.3
        glow_level = min(glow_level, 1.35) * (0.92 + 0.08 * self._respiro)
        glow_level *= self._light_intensity

        body = QRectF(14, 4, w - 24, h - 10)
        self._paint_body(painter, body, glow_level)
        panel = QRectF(body.x() + 15, body.y() + 15, body.width() - 30, 91)
        self._paint_top_panel(painter, panel)
        cavity_top = panel.bottom()
        self._paint_cavity_and_folders(painter, body, cavity_top, a,
                                       glow_level)
        self._paint_drawer_front(painter, body, cavity_top, a, glow_level)
        self._paint_light_beam(painter, body, cavity_top, a, glow_level)
        self._paint_button_tray(painter, body)
        self._paint_side_light(painter, body, glow_level)
        painter.end()

    _texture_brush: QBrush | None = None

    @classmethod
    def _texture(cls, painter: QPainter, rect: QRectF,
                 radius: float) -> None:
        """Textura metálica sutil: patrón cacheado, un solo relleno.

        Antes eran ~180 drawLine por fotograma y por superficie.
        """
        if cls._texture_brush is None:
            tile = QPixmap(6, 4)
            tile.fill(Qt.GlobalColor.transparent)
            tp = QPainter(tile)
            tp.setPen(QPen(QColor(255, 255, 255, 9), 1))
            tp.drawLine(0, 0, 0, 4)
            tp.setPen(QPen(QColor(0, 0, 0, 9), 1))
            tp.drawLine(1, 0, 1, 4)
            tp.setPen(QPen(QColor(255, 255, 255, 4), 1))
            tp.drawLine(3, 0, 3, 4)
            tp.setPen(QPen(QColor(0, 0, 0, 4), 1))
            tp.drawLine(4, 0, 4, 4)
            tp.end()
            cls._texture_brush = QBrush(tile)
        painter.save()
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        painter.setClipPath(path)
        painter.fillRect(rect, cls._texture_brush)
        painter.restore()

    def _shade(self, amount, alpha=255):
        r, g, b, _ = self.accent.getRgb()
        return QColor(*(round(c + (255 - c) * amount) for c in (r,g,b)), alpha)

    @staticmethod
    def _metal(top, bottom, *colors):
        gradient = QLinearGradient(0, top, 0, bottom)
        for i, color in enumerate(colors):
            gradient.setColorAt(i / (len(colors) - 1), QColor(color))
        return gradient

    def _paint_body(self, painter, body, glow_level):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(10, 12, 18, 155))
        painter.drawRoundedRect(body.translated(0, 3), 21, 21)
        painter.setBrush(self._metal(4, 360, "#696e79", "#4c505c", "#343843", "#424550"))
        painter.setPen(QPen(QBrush(self._metal(4, 45, "#a1a4ad", "#515661")), .75))
        painter.drawRoundedRect(body, 21, 21)
        self._texture(painter, body, 21)

    def _paint_top_panel(self, painter, panel):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._metal(panel.top(), panel.top()+15,
                                     "#333844", "#515560", "#595d68"))
        painter.drawRoundedRect(panel.adjusted(0, 0, 0, 16), 15, 15)
        painter.fillRect(panel.adjusted(0, 16, 0, 0),
                         self._metal(panel.top()+16, panel.bottom(), "#595d68", "#484c59"))
        self._texture(painter, panel.adjusted(0, 0, 0, 16), 15)
        # Texto dinámico monoespaciado con tracking amplio, con fundido
        # suave al cambiar de estado (sin saltos).
        self._sync_panel_text()
        painter.setFont(self._panel_font())
        text = self._panel_display_text(panel.width() - 26)
        painter.setPen(QColor(255, 255, 255, int(165 * self._panel_alpha)))
        painter.drawText(panel, Qt.AlignmentFlag.AlignCenter, text)

    def _panel_font(self) -> QFont:
        # Tracking amplio para estados cortos; compacto si el nombre del
        # proyecto es largo, para que quepa más texto antes de elidir.
        if len(self._panel_shown) > 22:
            return app_font(9, weight=700, letter_spacing=1.0)
        return app_font(8.5, weight=500, letter_spacing=2.2)

    def _panel_display_text(self, width: float) -> str:
        """Texto del panel resumido con elipsis si el nombre es largo."""
        key = (self._panel_shown, int(width))
        if getattr(self, "_panel_text_cache", None) is None:
            self._panel_text_cache = {}
        cached = self._panel_text_cache.get(key)
        if cached is None:
            cached = QFontMetrics(self._panel_font()).elidedText(
                self._panel_shown, Qt.TextElideMode.ElideMiddle,
                max(10, int(width)))
            if len(self._panel_text_cache) > 16:
                self._panel_text_cache.clear()
            self._panel_text_cache[key] = cached
        return cached

    def _paint_cavity_and_folders(self, painter, body, cavity_top, a,
                                  glow_level) -> None:
        x, y = body.center().x(), cavity_top
        gap = 26 + 24 * a
        painter.save()
        painter.translate(x, y)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.fillRect(QRectF(-113, 0, 226, gap + 4),
                         self._metal(0, gap, "#21151b", self.accent.darker(235)))
        for sign in (-1, 1):
            rail = QPainterPath()
            rail.moveTo(sign*98, 0)
            rail.lineTo(sign*94, 0)
            rail.lineTo(sign*103, gap)
            rail.lineTo(sign*109, gap)
            painter.fillPath(rail, QColor(255, 255, 255, 50))
        # Cuatro carpetas escalonadas, visibles incluso en reposo.
        for i, fraction in enumerate((0, .17, .43, .70)):
            top = gap * fraction
            half = 90 + 3.6 * i
            tint = self._shade(.16 * i)
            painter.setBrush(self._metal(top, top + gap*.36,
                                         tint.lighter(121), tint, tint.darker(124)))
            painter.drawRoundedRect(QRectF(-half, top, half*2, gap+5-top), 6, 6)
        painter.scale(1, .19)
        spill = QRadialGradient(0, 0, 135)
        spill.setColorAt(0, self._shade(.12, min(200, int(128*self._light_intensity))))
        spill.setColorAt(1, self._shade(0, 0))
        painter.fillRect(QRectF(-135, -135, 270, 270), spill)
        painter.restore()

    def _paint_drawer_front(self, painter, body, cavity_top, a, glow_level):
        painter.save()
        painter.translate(body.center().x(), cavity_top + 26 + 24*a)
        painter.setPen(Qt.PenStyle.NoPen)
        height = 115 - 10*a
        face = QPainterPath()
        face.moveTo(-118, 0)
        face.lineTo(118, 0)
        face.quadTo(124, 0, 123, 9)
        face.lineTo(114, height-10)
        face.quadTo(113, height, 102, height)
        face.lineTo(-102, height)
        face.quadTo(-113, height, -114, height-10)
        face.lineTo(-123, 9)
        face.quadTo(-124, 0, -118, 0)
        for offset in range(2, 23, 2):
            painter.fillPath(face.translated(0, offset), QColor(7, 10, 19, 18))
        painter.fillPath(face, self._metal(0, 12, "#a39ca0", "#666974"))
        painter.save()
        painter.setClipPath(face)
        painter.fillPath(face.translated(0, 4), self._metal(
            4, height, "#626673", "#494d59", "#424651", "#3c3f49"))
        painter.setOpacity(.6)
        painter.fillRect(face.boundingRect(), CabinetWidget._texture_brush)
        painter.restore()
        # Tirador con pestaña continua y ventana retroiluminada.
        handle = QPainterPath()
        handle.addRoundedRect(QRectF(-49, 18, 98, 36), 5, 5)
        tab = QPainterPath()
        tab.moveTo(-19, 52)
        tab.cubicTo(-8, 53, -15, 74, 0, 74)
        tab.cubicTo(15, 74, 8, 53, 19, 52)
        handle = handle.united(tab)
        for dy in range(1, 10):
            painter.fillPath(handle.translated(0, dy), QColor(8, 10, 16, 26))
        painter.setPen(QPen(QBrush(self._metal(18, 54, "#a2a5ae", "#373b45", "#222630")), .8))
        painter.setBrush(self._metal(18, 74, "#535762", "#363944", "#535660", "#363944"))
        painter.drawPath(handle)
        painter.setPen(Qt.PenStyle.NoPen)
        for r in range(1, 8):
            painter.setBrush(self._shade(0, int(12*self._light_intensity)))
            painter.drawRoundedRect(QRectF(-39-r, 24-r, 78+2*r, 24+2*r), 5+r, 5+r)
        lamp = QRadialGradient(0, 42, 43)
        lamp.setColorAt(0, self._shade(.56))
        lamp.setColorAt(.82, self._shade(.19))
        lamp.setColorAt(1, self.accent.darker(132))
        painter.setBrush(lamp)
        painter.drawRoundedRect(QRectF(-39, 24, 78, 24), 4, 4)
        painter.restore()

    def _sync_panel_text(self) -> None:
        """Fundido de salida/entrada cuando cambia el texto del panel."""
        desired = self.panel_text
        if self._reduce_animations:
            self._panel_shown = desired
            self._panel_pending = None
            self._panel_alpha = 1.0
            return
        if desired == self._panel_shown or desired == self._panel_pending:
            return
        self._panel_pending = desired
        if self._panel_anim is not None:
            self._panel_anim.stop()
        anim = QVariantAnimation(self)
        anim.setDuration(300)
        anim.setKeyValueAt(0.0, 1.0)
        anim.setKeyValueAt(0.5, 0.0)
        anim.setKeyValueAt(1.0, 1.0)
        anim.setEasingCurve(QEasingCurve.Type.InOutSine)

        def apply(value):
            v = float(value)
            # Intercambiar a mitad del fundido por TIEMPO, no por alfa:
            # el muestreo puede saltarse el instante de alfa casi cero
            # y el texto quedaría pegado en el estado anterior.
            if anim.currentTime() >= anim.duration() // 2 \
                    and self._panel_pending is not None:
                self._panel_shown = self._panel_pending
                self._panel_pending = None
            self._panel_alpha = v
            self.update()
        anim.valueChanged.connect(apply)
        self._panel_anim = anim
        anim.start()

    @staticmethod
    def _blur_image(image: QImage, factor: int = 7) -> QImage:
        """Desenfoque suave por reducción/ampliación con interpolación.

        Dos pasadas dejan cualquier borde (cono, halo, derrame) totalmente
        difuminado: no queda ni un corte recto visible.
        """
        w, h = image.width(), image.height()
        result = image
        for _ in range(2):
            small = result.scaled(
                max(2, w // factor), max(2, h // factor),
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            result = small.scaled(
                w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
        return result

    _dust_sprite_cache: QPixmap | None = None

    def _dust_sprite(self) -> QPixmap:
        if self._dust_sprite_cache is None:
            sprite = QPixmap(24, 24)
            sprite.fill(Qt.GlobalColor.transparent)
            sp = QPainter(sprite)
            dot = QRadialGradient(12, 12, 12)
            dot.setColorAt(0.0, self._shade(0.61, 150))
            dot.setColorAt(1.0, self._shade(0.46, 0))
            sp.setPen(Qt.PenStyle.NoPen)
            sp.setBrush(dot)
            sp.drawEllipse(QRectF(0, 0, 24, 24))
            sp.end()
            self._dust_sprite_cache = sprite
        return self._dust_sprite_cache

    def _render_light_layer(self, body, cavity_top, a,
                            glow_level) -> QImage:
        """Renderiza el haz en una imagen fuera de pantalla y lo difumina.

        Todo nace con degradados que caen a transparente y encima se
        aplica desenfoque real, así la luz se funde con el metal sin
        bloques cuadrados ni cortes. Se cachea por apertura/brillo
        cuantizados para no re-renderizar en cada fotograma del respiro.
        """
        key = (round(a * 16), round(glow_level * 16),
               self.width(), self.height())
        cached = self._light_cache.get(key)
        if cached is not None:
            return cached
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        painter = QPainter(layer)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        cx = body.center().x()
        mouth_y = cavity_top + 16 + a * 14
        mouth_half = body.width() * 0.30
        reach = 118 + 46 * a
        strength = glow_level * (0.30 + 0.70 * a)

        # Halo en la boca del cajón (radial, cae a cero en todos lados).
        halo = QRadialGradient(cx, mouth_y, body.width() * 0.52)
        halo.setColorAt(0.0, self._shade(0.22,
                                    int(min(110, 92 * strength))))
        halo.setColorAt(0.5, self._shade(0.04,
                                    int(min(66, 54 * strength))))
        halo.setColorAt(1.0, self._shade(0, 0))
        painter.setBrush(halo)
        painter.drawEllipse(QRectF(cx - body.width() * 0.52,
                                   mouth_y - body.width() * 0.52,
                                   body.width() * 1.04,
                                   body.width() * 1.04))

        # Cono volumétrico: se ensancha al bajar y se apaga en vertical;
        # el desenfoque posterior funde sus lados con el frente.
        for widen, alpha_scale in ((1.5, 0.5), (1.15, 0.78), (0.8, 1.0)):
            cone = QPainterPath()
            cone.moveTo(cx - mouth_half * widen * 0.7, mouth_y)
            cone.lineTo(cx + mouth_half * widen * 0.7, mouth_y)
            cone.lineTo(cx + mouth_half * widen, mouth_y + reach)
            cone.lineTo(cx - mouth_half * widen, mouth_y + reach)
            cone.closeSubpath()
            grad = QLinearGradient(cx, mouth_y, cx, mouth_y + reach)
            grad.setColorAt(0.0, self._shade(0.31, int(min(84, 70 * strength * alpha_scale))))
            grad.setColorAt(0.45, self._shade(0.1, int(min(40, 34 * strength * alpha_scale))))
            grad.setColorAt(1.0, self._shade(0, 0))
            painter.setBrush(grad)
            painter.drawPath(cone)

        # Derrame ascendente hacia el panel: elipse radial difuminada,
        # nunca un rectángulo recortado contra el panel.
        spill = QRadialGradient(cx, mouth_y - 6, mouth_half * 1.9)
        spill.setColorAt(0.0, self._shade(0.21,
                                     int(min(84, 68 * strength))))
        spill.setColorAt(0.6, self._shade(0.05,
                                     int(min(38, 30 * strength))))
        spill.setColorAt(1.0, self._shade(0, 0))
        painter.setBrush(spill)
        spill_r = mouth_half * 1.9
        painter.drawRect(QRectF(cx - spill_r, mouth_y - 6 - spill_r,
                                spill_r * 2, spill_r * 2))
        painter.end()

        blurred = self._blur_image(layer)
        if len(self._light_cache) > 48:
            self._light_cache.clear()
        self._light_cache[key] = blurred
        return blurred

    def _paint_light_beam(self, painter, body, cavity_top, a,
                          glow_level) -> None:
        """Iluminación volumétrica difuminada saliendo de la abertura.

        La capa de luz se compone en modo screen sobre el mueble ya
        pintado (baña panel y frente con falloff continuo, respetando la
        silueta redondeada) y el polvo flota encima con puntos suaves.
        """
        if glow_level < 0.04:
            return
        painter.save()
        clip = QPainterPath()
        clip.addRoundedRect(body, 24, 24)
        painter.setClipPath(clip)
        layer = self._render_light_layer(body, cavity_top, a, glow_level)
        painter.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_Screen)
        painter.drawImage(0, 0, layer)
        painter.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_SourceOver)

        if self._reduce_animations:
            painter.restore()
            return
        # Polvo en el haz: puntos con degradado radial (sin bordes duros).
        cx = body.center().x()
        mouth_y = cavity_top + 16 + a * 14
        mouth_half = body.width() * 0.30
        reach = 118 + 46 * a
        strength = glow_level * (0.30 + 0.70 * a)
        phase = self._respiro
        painter.setPen(Qt.PenStyle.NoPen)
        sprite = self._dust_sprite()
        for fx, fy, radius, seed in self._dust:
            drift_x = math.sin(phase * 6.283 + seed) * 5
            drift_y = math.cos(phase * 4.2 + seed * 1.7) * 4
            y = mouth_y + 8 + fy * (reach - 16) + drift_y
            half_at_y = mouth_half * (0.72 + 0.55 * fy)
            x = cx + (fx * 2 - 1) * half_at_y * 0.92 + drift_x
            twinkle = 0.45 + 0.55 * abs(math.sin(seed + phase * 3.1))
            alpha = int(min(150, 135 * strength * twinkle))
            if alpha < 8:
                continue
            size = radius * 5.2
            painter.setOpacity(alpha / 150)
            painter.drawPixmap(QRectF(x - size / 2, y - size / 2,
                                      size, size), sprite,
                               QRectF(sprite.rect()))
        painter.setOpacity(1.0)
        painter.restore()

    def _paint_button_tray(self, painter, body) -> None:
        """Bandeja hundida detrás de la fila de botones inferior."""
        tray = QRectF(body.center().x()-113, body.bottom()-87, 226, 74)
        painter.setBrush(self._metal(tray.top(), tray.bottom(), "#191c25", "#25262b"))
        painter.setPen(QPen(QColor(255, 255, 255, 24), .8))
        painter.drawRoundedRect(tray, 14, 14)

    def _paint_side_light(self, painter, body, glow_level):
        painter.save()
        painter.translate(body.x()-5, body.y()+38)
        painter.setPen(Qt.PenStyle.NoPen)
        halo = QRadialGradient(0, 54, 20)
        halo.setColorAt(0, self._shade(0, min(180, int(120*self._light_intensity))))
        halo.setColorAt(1, self._shade(0, 0))
        painter.fillRect(QRectF(-9, 34, 29, 40), halo)
        painter.setBrush(QColor(20, 17, 20, 220))
        painter.drawRoundedRect(QRectF(-3, 0, 6, 63), 3, 3)
        top = 42 - 40*min(glow_level, 1)
        painter.setBrush(self._metal(top, 63, self._shade(.56), self.accent,
                                     self.accent.darker(155)))
        painter.drawRoundedRect(QRectF(-3, top, 6, 63-top), 3, 3)
        painter.restore()


class DropZone(GlassFrame):
    """Zona de arrastrar y soltar (y clic) para el archivo de proyecto."""

    project_chosen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(radius=GLASS_MAIN_RADIUS, strong=True, parent=parent)
        self.setObjectName("panel")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(
            "Arrastra tu proyecto aquí o haz clic para elegirlo")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Elegir proyecto. Pulsa Intro para abrir.")
        self._project_path = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(3)
        self.cabinet = CabinetWidget()
        layout.addWidget(self.cabinet, alignment=Qt.AlignmentFlag.AlignCenter)
        # Área de texto de altura FIJA bajo la bandeja: nombre y ruta se
        # resumen con elipsis en una línea y jamás tapan los botones ni
        # descuadran el layout, por largo que sea el proyecto.
        self.title_label = ElidedLabel(
            "Arrastra tu proyecto aquí",
            mode=Qt.TextElideMode.ElideMiddle)
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setFont(app_font(13.5, weight=700))
        self.title_label.setFixedHeight(22)
        layout.addWidget(self.title_label)
        self.detail_label = ElidedLabel(
            "o haz clic · .drp · .prproj · .aep · .aepx",
            mode=Qt.TextElideMode.ElideMiddle, smart_path=True)
        self.detail_label.setObjectName("subtitulo")
        self.detail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail_label.setFixedHeight(18)
        layout.addWidget(self.detail_label)
        self.setFixedHeight(self.cabinet.height() + 22 + 18 + 3 * 2 + 8)
        self._set_border(active=False)

    def _set_border(self, active: bool) -> None:
        # Borde de cristal: luminoso en reposo, naranja al cargar/arrastrar.
        self.set_glass_active(active)
        self.cabinet.set_active(active)

    def set_project(self, path: str, animate: bool = True) -> None:
        self._project_path = path
        tooltip = f"{Path(path).name}\n{path}"
        self.title_label.set_full_text(Path(path).name, tooltip=tooltip)
        # Bajo el nombre va la carpeta que lo contiene, resumida.
        parent = str(Path(path).parent)
        self.detail_label.set_full_text(parent, tooltip=tooltip)
        self._set_border(active=True)
        self.cabinet.set_loaded(True, Path(path).name)
        if animate:
            self.cabinet.open_drawer()     # animación de abrir al cargar
        else:
            self.cabinet.apertura = 1.0

    def clear_project(self) -> None:
        self._project_path = ""
        self.title_label.set_full_text("Arrastra tu proyecto aquí")
        self.detail_label.set_full_text(
            "o haz clic · .drp · .prproj · .aep · .aepx")
        self._set_border(active=False)
        self.cabinet.reset()   # cerrada y texto inicial, sin cerrar la app

    @property
    def project_path(self) -> str:
        return self._project_path

    def enterEvent(self, event):  # noqa: N802
        # Cursor encima de la bandeja: se entreabre invitando a soltar.
        self.cabinet.hover_enter()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        # Cursor fuera: se vuelve a cerrar (si no hay proyecto cargado).
        self.cabinet.hover_leave()
        super().leaveEvent(event)

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.choose_file()
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.choose_file()
        else:
            super().keyPressEvent(event)

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Elige el archivo de proyecto", "",
            "Proyectos de edición (*.drp *.prproj *.aep *.aepx);;"
            "Todos los archivos (*.*)")
        if path:
            self.set_project(path)
            self.project_chosen.emit(path)

    def dragEnterEvent(self, event):  # noqa: N802
        if self._dropped_project(event) is not None:
            event.acceptProposedAction()
            self._set_border(active=True)
            self.cabinet.drag_enter()      # se abre más al arrastrar encima
        else:
            event.ignore()

    def dragLeaveEvent(self, event):  # noqa: N802
        self._set_border(active=bool(self._project_path))
        self.cabinet.drag_leave()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):  # noqa: N802
        path = self._dropped_project(event)
        if path is not None:
            event.acceptProposedAction()
            self.set_project(path)         # abre con animación
            self.project_chosen.emit(path)
        self._set_border(active=bool(self._project_path))

    @staticmethod
    def _dropped_project(event) -> str | None:
        mime = event.mimeData()
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            local = url.toLocalFile()
            if local and Path(local).suffix.lower() in PROJECT_EXTENSIONS:
                return local
        return None


class Worker(QObject):
    """Ejecuta analyze/organize fuera del hilo de la interfaz."""

    finished = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            last = 0.0

            def report(path):
                nonlocal last
                if monotonic() - last > 0.12:
                    last = monotonic()
                    self.progress.emit(path if path.startswith("Copiando ") else "Buscando en " + summarize_path(path, 2))
            result = self._fn(*self._args,
                              progress=report, **self._kwargs)
        except PermissionError as error:
            self.failed.emit(f"Sin acceso a {error.filename}. Revisa los permisos de la carpeta y vuelve a intentar.")
            return
        except Exception as error:  # se muestra al usuario, no se traga
            self.failed.emit(str(error))
            return
        self.finished.emit(result)



class _GlassDialog(QDialog):
    """Diálogo de cristal redondeado (configuración, ambiguos).

    Translúcido si el modo cristal está activo (con cristal nativo si
    la plataforma lo da); sólido cálido en modo opaco.
    """

    def __init__(self, parent=None, translucent: bool = True,
                 glass_opacity: float = 0.45):
        super().__init__(parent)
        self._translucent = bool(translucent)
        self._glass_opacity = max(0.0, min(1.0, float(glass_opacity)))
        self.setModal(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(macos_style.stylesheet(getattr(parent, "_light", False)))


    def paintEvent(self, event):  # noqa: N802
        light = getattr(self.parent(), "_light", False)
        painter = QPainter(self)
        base = QColor("#ffffff" if light else "#252527")
        if self._translucent and getattr(self, "_archiva_native_glass", None):
            base.setAlpha(int(15 + 225 * self._glass_opacity))
        painter.fillRect(self.rect(), base)
        painter.end()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if self._translucent and native_glass.glass_potential():
            QTimer.singleShot(
                0, self, lambda: native_glass.apply_native_glass(
                    self, radius=28,
                    tint_alpha=0.08 + 0.5 * self._glass_opacity))
        parent = self.parentWidget()
        if parent is not None:
            center = parent.frameGeometry().center()
            frame = self.frameGeometry()
            frame.moveCenter(center)
            self.move(frame.topLeft())


class SettingsDialog(_GlassDialog):
    """Pantalla de configuración: 4 secciones, guardado automático.

    Cada cambio se aplica en vivo sobre la ventana principal (detrás
    del diálogo se ve el efecto) y se persiste al instante; el botón
    «Listo» solo cierra.
    """

    def __init__(self, window: "MainWindow"):
        settings = window.settings
        super().__init__(
            window,
            translucent=settings.window_mode == "glass",
            glass_opacity=settings.glass_opacity / 100)
        self._window = window
        self.setWindowTitle("Archiva · Configuración")
        self.setFixedWidth(640)
        self.setMaximumHeight(848)
        self.resize(640, 700)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 34, 40, 30)
        outer.setSpacing(10)
        title = QLabel("Configuración")
        title.setObjectName("cfg_titulo")
        outer.addWidget(title)
        note = QLabel("Los cambios se aplican y se guardan automáticamente.")
        note.setObjectName("cfg_nota")
        outer.addWidget(note)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(360)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)
        body_widget = QWidget()
        body = QVBoxLayout(body_widget)
        body.setContentsMargins(2, 4, 10, 4)
        body.setSpacing(9)
        scroll.setWidget(body_widget)
        outer.addWidget(scroll, stretch=1)

        # ---------------------------------------------------- Apariencia
        body.addWidget(self._section("APARIENCIA"))
        mode_row = QHBoxLayout()
        self.glass_radio = QRadioButton("Liquid Glass" if self._window._glass_backend == "liquid-glass" else "Cristal")
        self.opaque_radio = QRadioButton("Completamente opaca")
        self.glass_radio.setChecked(settings.window_mode == "glass")
        self.opaque_radio.setChecked(settings.window_mode == "opaque")
        mode_row.addWidget(self.glass_radio)
        mode_row.addWidget(self.opaque_radio)
        mode_row.addStretch(1)
        body.addLayout(mode_row)
        self.glass_radio.toggled.connect(
            lambda checked: checked and self._set_window_mode("glass"))
        self.opaque_radio.toggled.connect(
            lambda checked: checked and self._set_window_mode("opaque"))

        body.addLayout(self._slider_row(
            "Opacidad del cristal", "opacity_slider",
            settings.glass_opacity, 0, 100, "%",
            self._on_opacity_changed))
        self.opacity_note = QLabel(
            "Vista previa en vivo. Aunque lo pongas en 0%, queda un "
            "velo mínimo para que el texto se lea sobre fondos claros.")
        self.opacity_note.setObjectName("cfg_nota")
        self.opacity_note.setWordWrap(True)
        body.addWidget(self.opacity_note)
        body.addLayout(self._slider_row(
            "Difuminado del fondo", "blur_slider", settings.glass_blur,
            0, 100, "%", self._on_blur_changed))
        body.addWidget(self._section("COLOR DE ACENTO"))
        self.accent_picker = AccentPicker(settings.accent)
        self.accent_picker.changed.connect(self._window.set_accent)
        body.addWidget(self.accent_picker)
        body.addLayout(self._slider_row(
            "Intensidad de la luz de la bandeja", "light_slider",
            settings.light_intensity, 0, 150, "%",
            lambda value: self._window.update_setting(
                "light_intensity", value)))
        self._sync_opacity_enabled()

        # -------------------------------------------------- Organización
        body.addWidget(self._section("ORGANIZACIÓN"))
        default_row = QHBoxLayout()
        default_row.addWidget(QLabel("Modo por defecto al abrir:"))
        self.default_copy_radio = QRadioButton("Copiar")
        self.default_move_radio = QRadioButton("Mover")
        self.default_copy_radio.setChecked(settings.default_mode == "copy")
        self.default_move_radio.setChecked(settings.default_mode == "move")
        default_row.addWidget(self.default_copy_radio)
        default_row.addWidget(self.default_move_radio)
        default_row.addStretch(1)
        body.addLayout(default_row)
        self.default_copy_radio.toggled.connect(
            lambda checked: checked and self._window.update_setting(
                "default_mode", "copy"))
        self.default_move_radio.toggled.connect(
            lambda checked: checked and self._window.update_setting(
                "default_mode", "move"))
        default_note = QLabel(
            "Solo manda al arrancar: al dar Continuar tras organizar, "
            "el modo siempre regresa a Copiar por seguridad.")
        default_note.setObjectName("cfg_nota")
        default_note.setWordWrap(True)
        body.addWidget(default_note)

        self.folders_label = ElidedLabel(
            "", mode=Qt.TextElideMode.ElideMiddle, smart_path=True)
        self.folders_label.setFixedHeight(20)
        body.addWidget(self.folders_label)
        self.destination_label = ElidedLabel(
            "", mode=Qt.TextElideMode.ElideMiddle, smart_path=True)
        self.destination_label.setFixedHeight(20)
        body.addWidget(self.destination_label)
        self._refresh_folder_labels()
        folders_note = QLabel(
            "Se recuerdan entre sesiones: al cambiarlas en la ventana "
            "principal se guardan solas.")
        folders_note.setObjectName("cfg_nota")
        folders_note.setWordWrap(True)
        body.addWidget(folders_note)
        self.reset_folders_button = QPushButton(
            "Restablecer carpetas (Escritorio y Descargas)")
        self.reset_folders_button.setCursor(
            Qt.CursorShape.PointingHandCursor)
        self.reset_folders_button.clicked.connect(
            self._reset_folders)
        body.addWidget(self.reset_folders_button)

        ambiguous_row = QHBoxLayout()
        ambiguous_row.addWidget(QLabel("Archivos ambiguos:"))
        self.ambiguous_skip_radio = QRadioButton("Dejarlos fuera")
        self.ambiguous_ask_radio = QRadioButton("Preguntarme cuál usar")
        self.ambiguous_skip_radio.setChecked(
            settings.ambiguous_mode == "skip")
        self.ambiguous_ask_radio.setChecked(
            settings.ambiguous_mode == "ask")
        ambiguous_row.addWidget(self.ambiguous_skip_radio)
        ambiguous_row.addWidget(self.ambiguous_ask_radio)
        ambiguous_row.addStretch(1)
        body.addLayout(ambiguous_row)
        self.ambiguous_skip_radio.toggled.connect(
            lambda checked: checked and self._window.update_setting(
                "ambiguous_mode", "skip"))
        self.ambiguous_ask_radio.toggled.connect(
            lambda checked: checked and self._window.update_setting(
                "ambiguous_mode", "ask"))

        # ----------------------------------------------------- Seguridad
        body.addWidget(self._section("SEGURIDAD"))
        self.confirm_move_check = QCheckBox(
            "Confirmar antes de mover archivos")
        self.confirm_move_check.setChecked(settings.confirm_move)
        self.confirm_move_check.toggled.connect(
            lambda checked: self._window.update_setting(
                "confirm_move", checked))
        body.addWidget(self.confirm_move_check)
        self.confirm_trash_check = QCheckBox(
            "Confirmar antes de enviar el proyecto original a la papelera")
        self.confirm_trash_check.setChecked(settings.confirm_trash)
        self.confirm_trash_check.toggled.connect(
            lambda checked: self._window.update_setting(
                "confirm_trash", checked))
        body.addWidget(self.confirm_trash_check)
        trash_note = QLabel(
            "La casilla de eliminar el original siempre arranca "
            "desmarcada; eso no es configurable, por seguridad.")
        trash_note.setObjectName("cfg_nota")
        trash_note.setWordWrap(True)
        body.addWidget(trash_note)

        # ------------------------------------------- Rendimiento y extras
        body.addWidget(self._section("RENDIMIENTO Y EXTRAS"))
        self.reduce_check = QCheckBox(
            "Reducir animaciones (sin respiro, polvo ni brillos)")
        self.reduce_check.setChecked(settings.reduce_animations)
        self.reduce_check.toggled.connect(
            lambda checked: self._window.update_setting(
                "reduce_animations", checked))
        body.addWidget(self.reduce_check)

        extras = QHBoxLayout()
        self.reset_button = QPushButton("Restablecer configuración")
        self.reset_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_button.clicked.connect(self._reset_all)
        extras.addWidget(self.reset_button)
        extras.addStretch(1)
        self.about_label = QLabel(f"Acerca de Archiva · v{VERSION}")
        self.about_label.setObjectName("cfg_nota")
        extras.addWidget(self.about_label)
        body.addLayout(extras)
        body.addStretch(1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.done_button = QPushButton("Listo")
        self.done_button.setObjectName("cfg_principal")
        self.done_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.done_button.setDefault(True)
        self.done_button.clicked.connect(self.accept)
        buttons.addWidget(self.done_button)
        outer.addLayout(buttons)

    # ---------------------------------------------------------- helpers
    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("cfg_seccion")
        return label

    def _slider_row(self, label_text, attr, value, minimum, maximum,
                    suffix, on_change) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        label = QLabel(label_text)
        label.setFixedWidth(215)
        label.setWordWrap(True)
        row.addWidget(label)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setAccessibleName(label_text)
        slider.setRange(minimum, maximum)
        slider.setValue(int(value))
        slider.setCursor(Qt.CursorShape.PointingHandCursor)
        setattr(self, attr, slider)
        row.addWidget(slider, stretch=1)
        value_label = QLabel(f"{int(value)}{suffix}")
        value_label.setObjectName("cfg_valor")
        value_label.setFixedWidth(52)
        value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        setattr(self, attr + "_value", value_label)
        row.addWidget(value_label)

        def changed(new_value):
            value_label.setText(f"{new_value}{suffix}")
            on_change(new_value)
        slider.valueChanged.connect(changed)
        return row

    def _set_window_mode(self, mode: str) -> None:
        self._translucent = mode == "glass"
        self._window.update_setting("window_mode", mode)
        if mode == "opaque":
            native_glass.remove_native_glass(self)
        elif self.isVisible() and native_glass.glass_potential():
            native_glass.apply_native_glass(self, radius=28, tint_alpha=0.08 + 0.5 * self._glass_opacity)
        self._sync_opacity_enabled()
        self.update()

    def _on_opacity_changed(self, value: int) -> None:
        self._glass_opacity = value / 100
        self._window.update_setting("glass_opacity", value)
        native_glass.update_material(self, self._window.settings)
        self.update()

    def _on_blur_changed(self, value):
        self._window.update_setting("glass_blur", value)
        native_glass.update_material(self, self._window.settings)

    def _sync_opacity_enabled(self) -> None:
        enabled = self._window.settings.window_mode == "glass"
        self.opacity_slider.setEnabled(enabled)
        self.opacity_slider_value.setEnabled(enabled)
        self.opacity_note.setEnabled(enabled)
        if sys.platform == "win32":
            enabled = False
            self.opacity_note.setText("Windows controla el difuminado según el efecto disponible. Puedes ajustar la opacidad.")
        self.blur_slider.setEnabled(enabled)
        self.blur_slider_value.setEnabled(enabled)

    def _refresh_folder_labels(self) -> None:
        settings = self._window.settings
        folders = " · ".join(settings.search_folders) or "ninguna"
        self.folders_label.set_full_text(
            f"Buscar faltantes en: {folders}",
            tooltip="\n".join(settings.search_folders))
        destination = settings.destination or "sin elegir todavía"
        self.destination_label.set_full_text(
            f"Carpeta destino: {destination}",
            tooltip=settings.destination or destination)

    def _reset_folders(self) -> None:
        self._window.reset_folder_defaults()
        self._refresh_folder_labels()

    def _reset_all(self) -> None:
        answer = QMessageBox.question(
            self, "Restablecer configuración",
            "¿Volver a los valores por defecto? Se restablecen "
            "apariencia, organización, seguridad y rendimiento.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._window.reset_settings()
        # Reflejar los valores nuevos sin disparar guardados en cadena.
        settings = self._window.settings
        self.accent_picker.set_color(settings.accent, False)
        blockers = [self.glass_radio, self.opaque_radio,
                    self.opacity_slider, self.blur_slider, self.light_slider,
                    self.default_copy_radio, self.default_move_radio,
                    self.ambiguous_skip_radio, self.ambiguous_ask_radio,
                    self.confirm_move_check, self.confirm_trash_check,
                    self.reduce_check]
        for widget in blockers:
            widget.blockSignals(True)
        try:
            self.glass_radio.setChecked(settings.window_mode == "glass")
            self.opaque_radio.setChecked(settings.window_mode == "opaque")
            self.blur_slider.setValue(settings.glass_blur)
            self.blur_slider_value.setText(f"{settings.glass_blur}%")
            self.opacity_slider.setValue(settings.glass_opacity)
            self.opacity_slider_value.setText(
                f"{settings.glass_opacity}%")
            self.light_slider.setValue(settings.light_intensity)
            self.light_slider_value.setText(
                f"{settings.light_intensity}%")
            self.default_copy_radio.setChecked(
                settings.default_mode == "copy")
            self.default_move_radio.setChecked(
                settings.default_mode == "move")
            self.ambiguous_skip_radio.setChecked(
                settings.ambiguous_mode == "skip")
            self.ambiguous_ask_radio.setChecked(
                settings.ambiguous_mode == "ask")
            self.confirm_move_check.setChecked(settings.confirm_move)
            self.confirm_trash_check.setChecked(settings.confirm_trash)
            self.reduce_check.setChecked(settings.reduce_animations)
        finally:
            for widget in blockers:
                widget.blockSignals(False)
        self._translucent = settings.window_mode == "glass"
        self._glass_opacity = settings.glass_opacity / 100
        native_glass.update_material(self, settings)
        self._sync_opacity_enabled()
        self._refresh_folder_labels()
        self.update()


class AmbiguousChoiceDialog(_GlassDialog):
    """Elegir cuál candidato usar para UN archivo ambiguo (o saltarlo).

    Cancelar (o cerrar) significa no organizar nada.
    """

    def __init__(self, asset, parent=None, translucent: bool = True,
                 glass_opacity: float = 0.45):
        super().__init__(parent, translucent=translucent,
                         glass_opacity=glass_opacity)
        self.asset = asset
        self.setWindowTitle("Archiva · Archivo ambiguo")
        self.setFixedWidth(600)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 34, 40, 30)
        layout.setSpacing(10)
        title = QLabel("¿Cuál archivo uso?")
        title.setObjectName("cfg_titulo")
        layout.addWidget(title)
        intro = QLabel(
            f"Encontré varias copias de «{asset.name}» y no sé cuál es "
            f"la buena. Elige una o sáltalo (quedará fuera).")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.candidate_radios: list[QRadioButton] = []
        for candidate in asset.candidates:
            radio = QRadioButton(summarize_path(candidate, keep_parts=4))
            radio.setToolTip(candidate)
            radio.setProperty("candidate_path", candidate)
            self.candidate_radios.append(radio)
            layout.addWidget(radio)
        self.skip_radio = QRadioButton("Saltarlo (dejarlo fuera)")
        layout.addWidget(self.skip_radio)
        if self.candidate_radios:
            self.candidate_radios[0].setChecked(True)
        else:
            self.skip_radio.setChecked(True)
        buttons = QHBoxLayout()
        self.cancel_button = QPushButton("Cancelar")
        self.cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        self.use_button = QPushButton("Usar elegido")
        self.use_button.setObjectName("cfg_principal")
        self.use_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.use_button.setDefault(True)
        self.use_button.clicked.connect(self.accept)
        buttons.addWidget(self.use_button)
        layout.addLayout(buttons)

    @property
    def chosen_path(self) -> str | None:
        for radio in self.candidate_radios:
            if radio.isChecked():
                return str(radio.property("candidate_path"))
        return None


class CompletionDialog(QDialog):
    """Ventana propia (no nativa) de finalización, centrada sobre la app.

    Sustituye al QMessageBox.information que en macOS coincidía con el
    cierre inesperado al terminar: es un QDialog estilizado, sin efectos
    gráficos (sombras/opacidad) y se muestra con open() (sin bucle modal
    anidado) cuando las animaciones ya se asentaron. Continuar (o cerrar
    con X) emite finished y la ventana principal vuelve a su estado
    inicial sin cerrarse.
    """

    def __init__(self, result: dict, mode: str, parent=None,
                 translucent: bool | None = None,
                 glass_opacity: float = 0.45):
        super().__init__(parent)
        self.result = result
        self._translucent = (native_glass.glass_potential()
                             if translucent is None else translucent)
        self._glass_opacity = max(0.0, min(1.0, float(glass_opacity)))
        self.mode = mode
        plan = result.get("plan") or {}
        self.destination = str(
            plan.get("destino")
            or (Path(result["manifest"]).parent
                if result.get("manifest") else ""))
        self.setWindowTitle("Archiva · Proyecto organizado")
        self.setModal(True)
        self.setFixedWidth(580)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(macos_style.stylesheet(getattr(parent, "_light", False)))


        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 36, 40, 34)
        layout.setSpacing(11)

        title = QLabel("Revisa el resultado" if result.get("parcial") else "¡Listo! Proyecto organizado")
        title.setObjectName("fin_titulo")
        layout.addWidget(title)

        self.message_label = QLabel(
            "Ya se movieron tus archivos." if mode == "move"
            else "Ya se copiaron tus archivos.")
        if result.get("parcial"):
            self.message_label.setText("Algunas acciones no se completaron.")
        layout.addWidget(self.message_label)

        layout.addWidget(self._small_label("Carpeta de destino"))
        # Campo de solo lectura: la ruta completa se puede verificar y
        # copiar, se desplaza en una línea y no rompe el diálogo.
        self.destination_label = QLineEdit(self.destination or "—")
        self.destination_label.setObjectName("fin_ruta")
        self.destination_label.setReadOnly(True)
        self.destination_label.setCursorPosition(0)
        self.destination_label.setToolTip(self.destination)
        layout.addWidget(self.destination_label)

        self.counts_label = QLabel(self._counts_text())
        self.counts_label.setWordWrap(True)
        layout.addWidget(self.counts_label)

        if result.get("proyecto_destino"):
            tipo = ("reenlazado" if result.get("proyecto_tipo") == "reenlazado"
                    else "copia exacta")
            project_label = ElidedLabel(
                f"Proyecto en la carpeta nueva ({tipo}, único, con su "
                f"nombre original): {result['proyecto_destino']}",
                mode=Qt.TextElideMode.ElideMiddle)
            project_label.setFixedHeight(20)
            layout.addWidget(project_label)
        if result.get("nota_eliminacion_original"):
            elimination = ElidedLabel(
                str(result["nota_eliminacion_original"]),
                mode=Qt.TextElideMode.ElideMiddle)
            elimination.setFixedHeight(20)
            layout.addWidget(elimination)
        if result.get("nota_reenlace"):
            note = QLabel(str(result["nota_reenlace"]))
            note.setWordWrap(True)
            layout.addWidget(note)
        if result.get("parcial"):
            warning = QLabel(
                "Operación parcial. Para saber qué archivos se conservaron, "
                "revisa el registro (manifest) en la carpeta destino.")
            warning.setObjectName("fin_aviso")
            warning.setWordWrap(True)
            layout.addWidget(warning)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        self.open_folder_button = QPushButton("Abrir carpeta")
        self.open_folder_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_folder_button.setEnabled(bool(self.destination))
        self.open_folder_button.clicked.connect(self._open_folder)
        buttons.addWidget(self.open_folder_button)
        self.manifest_button = QPushButton("Ver registro")
        self.manifest_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.manifest_button.setEnabled(bool(result.get("manifest")))
        self.manifest_button.clicked.connect(self._open_manifest)
        buttons.addWidget(self.manifest_button)
        buttons.addStretch(1)
        self.continue_button = QPushButton("Continuar")
        self.continue_button.setObjectName("fin_continuar")
        self.continue_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.continue_button.setDefault(True)
        self.continue_button.clicked.connect(self.accept)
        buttons.addWidget(self.continue_button)
        layout.addLayout(buttons)
        self.continue_button.setFocus()

    @staticmethod
    def _small_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("fin_etiqueta")
        return label

    def _counts_text(self) -> str:
        entries = self.result.get("archivos") or []
        counts: dict[str, int] = {}
        for entry in entries:
            estado = entry.get("estado", "")
            counts[estado] = counts.get(estado, 0) + 1
        resumen = (self.result.get("resumen") or {}).get("por_estado", {})
        done = (counts.get("copiado", 0) + counts.get("movido", 0)
                + counts.get("reenlazado", 0))
        parts = []
        if done:
            verbo = "movidos" if self.mode == "move" else "copiados"
            parts.append(f"{done} archivos {verbo}")
        if counts.get("ya_en_destino"):
            parts.append(f"{counts['ya_en_destino']} ya en destino")
        if counts.get("copiado_sin_retirar"):
            parts.append(
                f"{counts['copiado_sin_retirar']} copiados sin retirar")
        for status in ("ambiguo", "faltante"):
            if resumen.get(status):
                parts.append(f"{resumen[status]} {status}")
        return "  ·  ".join(parts) if parts else "Sin archivos recopilados."

    def _open_folder(self) -> None:
        if self.destination:
            open_path(self.destination)

    def _open_manifest(self) -> None:
        manifest = self.result.get("manifest")
        if manifest:
            open_path(str(manifest))

    def paintEvent(self, event):  # noqa: N802
        # Tarjeta de cristal flotante: sombra suave, translúcida, radio 28.
        light = getattr(self.parent(), "_light", False)
        painter = QPainter(self)
        base = QColor("#ffffff" if light else "#252527")
        if self._translucent and getattr(self, "_archiva_native_glass", None):
            base.setAlpha(int(15 + 225 * self._glass_opacity))
        painter.fillRect(self.rect(), base)
        painter.end()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if self._translucent and native_glass.glass_potential():
            QTimer.singleShot(0, self, lambda: native_glass
                              .apply_native_glass(
                                  self, radius=28,
                                  tint_alpha=0.08
                                  + 0.5 * self._glass_opacity))
        parent = self.parentWidget()
        if parent is not None:
            center = parent.frameGeometry().center()
            frame = self.frameGeometry()
            frame.moveCenter(center)
            self.move(frame.topLeft())


def show_error_dialog(message: str, parent=None) -> None:
    """Diálogo de error propio (no nativo), sin efectos gráficos."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Archiva · Algo salió mal")
    dialog.setModal(True)
    dialog.setMinimumWidth(460)
    dialog.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    dialog.setStyleSheet(f"""
        QDialog {{ background: rgba(42,34,30,246);
                   border: 1px solid rgba(255,255,255,70);
                   border-radius: 24px; }}
        QLabel {{ color: {TEXT}; font-family: {APP_FONT}; font-size: 13px;
                  background: transparent; }}
        QLabel#err_titulo {{ font-size: 20px; font-weight: 800; }}
        QPushButton {{ background: rgba(255,255,255,28);
                       border: 1px solid rgba(255,255,255,60);
                       border-radius: 17px; padding: 10px 24px; color: {TEXT};
                       font-family: {MONO}; font-size: 12px; }}
        QPushButton:hover {{ background: rgba(255,255,255,48);
                             border: 1px solid rgba(255,178,122,200);
                             color: #ffffff; }}
    """)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(24, 20, 24, 18)
    layout.setSpacing(10)
    title = QLabel("Algo salió mal")
    title.setObjectName("err_titulo")
    layout.addWidget(title)
    body = QLabel(message)
    body.setWordWrap(True)
    body.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextSelectableByMouse)
    layout.addWidget(body)
    hint = QLabel(f"El detalle quedó en {ERROR_LOG_PATH}")
    hint.setWordWrap(True)
    layout.addWidget(hint)
    row = QHBoxLayout()
    row.addStretch(1)
    button = QPushButton("Entendido")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setDefault(True)
    button.clicked.connect(dialog.accept)
    row.addWidget(button)
    layout.addLayout(row)
    dialog.open()
    # Referencia viva hasta que se cierre (open() no bloquea).
    dialog.finished.connect(dialog.deleteLater)
    show_error_dialog._last = dialog  # type: ignore[attr-defined]



class MainWindow(QMainWindow):
    def __init__(self, settings_store: SettingsStore | None = None):
        super().__init__()
        load_montserrat()
        app = QApplication.instance()
        if app is not None:
            app.setFont(app_font(13))
            app.setOrganizationName("Archiva")
            app.setApplicationName("Archiva")
        self.setWindowTitle("Archiva")
        self._mac_chrome = sys.platform == "darwin" and app.platformName() == "cocoa"
        if self._mac_chrome:
            self.setWindowFlag(Qt.WindowType.ExpandedClientAreaHint, True)
            self.setWindowFlag(Qt.WindowType.NoTitleBarBackgroundHint, True)
        # Configuración persistente (pantalla ⚙): se carga al arrancar
        # y cada cambio se aplica en vivo y se guarda solo.
        self.settings_store = settings_store or SettingsStore()
        self.settings = self.settings_store.load()
        # Ventana translúcida: en Mac/Windows el cristal nativo deja
        # ver lo que hay detrás; en el resto pinta el fondo cálido.
        # En modo opaco no hay transparencia real aunque se soporte.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._native_glass = (self.settings.window_mode == "glass"
                              and native_glass.glass_potential())
        self._glass_backend = "painted"
        self.resize(1120, 800)
        self.setMinimumSize(940, 650)
        self._cancel = Event()
        self._light = app.styleHints().colorScheme() == Qt.ColorScheme.Light
        self._contrast = False
        if sys.platform == "darwin" and app.platformName() == "cocoa":
            try:
                from AppKit import NSWorkspace
                workspace = NSWorkspace.sharedWorkspace()
                self._contrast = workspace.accessibilityDisplayShouldIncreaseContrast()
                if workspace.accessibilityDisplayShouldReduceMotion():
                    self.settings.reduce_animations = True
            except (ImportError, AttributeError):
                pass
        self.search_folders: list[str] = []
        self._last_assets: list = []
        self._reviewed = None
        self._settings_dialog: SettingsDialog | None = None
        self._ambiguous_dialog: AmbiguousChoiceDialog | None = None
        self._preview_ready = False
        self._thread: QThread | None = None
        self._worker: Worker | None = None
        self._busy = False
        self._completion_pending = False
        self._pending_done = None
        self._pending_result = None
        self._job_settled = True
        self._completion_dialog: CompletionDialog | None = None
        self._row_anims: list = []
        self._row_anim_data: list = []
        self._build_ui()
        if sys.platform == "darwin" and app.platformName() == "cocoa":
            file_menu = self.menuBar().addMenu("Archivo")
            file_menu.addAction("Abrir proyecto…", self.drop_zone.choose_file)
            file_menu.addAction("Analizar proyecto", self.analyze_button.click)
            file_menu.addAction("Configuración…", self.settings_button.click)
            self.menuBar().addMenu("Ayuda").addAction("Primeros pasos", self._guide)
        self._theme()
        app.styleHints().colorSchemeChanged.connect(self._theme)
        for key, action in (("Ctrl+O", self.drop_zone.choose_file),
                            ("Ctrl+F", self.search.setFocus),
                            ("Ctrl+,", self.open_settings),
                            ("Ctrl+Return", self.analyze_button.click),
                            ("Escape", self._escape)):
            QShortcut(QKeySequence(key), self).activated.connect(action)
        if self.auto_updates.isChecked():
            QTimer.singleShot(3500, self, lambda: updates.check(self, False))
        self._accent_timer = QTimer(self)
        self._accent_timer.setSingleShot(True)
        self._accent_timer.timeout.connect(lambda: self.settings_store.save(self.settings))
        self._apply_loaded_settings()
        self.set_accent(self.settings.accent, False)
        if self._native_glass:
            self._apply_native_glass_mode(True)
        app = QApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(
                self._on_application_state)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        central = BackgroundWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        # Panel principal de cristal esmerilado (radio 32, sombra suave)
        # flotando sobre el fondo cálido desenfocado, como la referencia.
        self.glass_panel = GlassFrame(radius=GLASS_MAIN_RADIUS, shadow=True,
                                      strong=True)
        outer.addWidget(self.glass_panel)
        root = QHBoxLayout(self.glass_panel)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        rail = QVBoxLayout()
        rail.setContentsMargins(12, 38 if self._mac_chrome else 15, 10, 14)
        rail.setSpacing(6)
        rail.addLayout(self._build_header())
        side = QWidget()
        left = self._build_left_column()
        left.setContentsMargins(0, 0, 0, 0)
        side.setLayout(left)
        self.sidebar = QScrollArea()
        self.sidebar.setWidgetResizable(True)
        self.sidebar.setFrameShape(QFrame.Shape.NoFrame)
        self.sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar.setFixedWidth(308)
        self.sidebar.setWidget(side)
        rail.addWidget(self.sidebar, 1)
        rail.addWidget(self.destination_panel)
        root.addLayout(rail)
        root = QVBoxLayout()
        self.glass_panel.layout().addLayout(root, 1)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(12)
        title_row = QHBoxLayout()
        title = QLabel("Recursos del proyecto")
        title.setObjectName("workspaceTitle")
        title_row.addWidget(title, 1)
        title_row.addWidget(self.help_button)
        title_row.addWidget(self.settings_button)
        root.addLayout(title_row)
        root.addLayout(self._build_right_column(), 1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)          # indeterminada (shimmer)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.hide()
        root.addWidget(self.progress_bar)

        self.status_label = QLabel()
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setObjectName("estado")
        self.status_label.setWordWrap(True)
        self.status_label.setMinimumHeight(34)
        self.status_label.setMaximumHeight(34)
        self._status_effect = QGraphicsOpacityEffect(self.status_label)
        self._status_effect.setOpacity(1.0)
        self._status_effect.setEnabled(False)
        self.status_label.setGraphicsEffect(self._status_effect)
        self._status_anim: QPropertyAnimation | None = None
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        bottom.addWidget(self.status_label, stretch=1)
        self.cancel_button = AnimatedButton("Cancelar análisis")
        self.cancel_button.clicked.connect(self._escape)
        self.cancel_button.hide()
        bottom.addWidget(self.cancel_button)
        root.addLayout(bottom)
        self._set_status(INITIAL_STATUS, animate=False)

    # ------------------------------------------------ cristal nativo
    def _apply_native_glass_mode(self, native: bool) -> None:
        """Ajusta alfas según haya cristal real detrás o pintado."""
        changed = self._native_glass != native
        self._native_glass = native
        if changed:
            self._style_material()
        central = self.centralWidget()
        if isinstance(central, BackgroundWidget):
            central.set_native_glass(native)
        for frame in self.findChildren(GlassFrame):
            frame.set_native_glass(native)


    # ------------------------------------------------- configuración ⚙
    def _apply_loaded_settings(self) -> None:
        """Aplica al arrancar lo guardado (sin re-guardarlo)."""
        settings = self.settings
        for folder in settings.search_folders:
            self.add_search_folder(folder, save=False)
        if settings.destination:
            self.set_destination(settings.destination, save=False)
        if settings.default_mode == "move":
            self.mode_control.set_mode("move", animate=False)
            self._on_mode_changed("move")
        self._apply_appearance()
        self._apply_reduce_animations()

    def update_setting(self, key: str, value) -> None:
        """Cambia un ajuste: aplica en vivo y guarda automáticamente."""
        setattr(self.settings, key, value)
        self.settings.validated()
        self.settings_store.save(self.settings)
        if key in ("glass_blur", "glass_opacity"):
            native_glass.update_material(self, self.settings)
        if key in ("window_mode", "glass_opacity", "light_intensity"):
            self._apply_appearance()
        elif key == "reduce_animations":
            self._apply_reduce_animations()
            self._update_ambient()

    def _style_material(self):
        use = self.settings.window_mode == "glass" and self._native_glass
        self.setStyleSheet(macos_style.stylesheet(self._light, self._contrast)
                           + (macos_style.glass(self._light) if use else ""))

    def _apply_appearance(self) -> None:
        """Modo de ventana + opacidad + luz, en vivo y sin reiniciar."""
        settings = self.settings
        opacity = settings.glass_opacity / 100
        opaque = settings.window_mode == "opaque"
        central = self.centralWidget()
        if isinstance(central, BackgroundWidget):
            central.set_opaque_mode(opaque)
            central.set_glass_opacity(opacity)
        for frame in self.findChildren(GlassFrame):
            frame.set_opaque_mode(opaque)
            frame.set_glass_opacity(opacity)
        self.drop_zone.cabinet.set_light_intensity(
            settings.light_intensity / 100)
        if opaque:
            # Completamente opaca: fuera cristal nativo aunque exista.
            if self._glass_backend != "painted":
                native_glass.remove_native_glass(self)
                self._glass_backend = "painted"
            self._apply_native_glass_mode(False)
            return
        # Liquid Glass: nativo si la plataforma lo da (ARCHIVA_GLASS=0
        # sigue forzando el pintado), si no cristal pintado con el
        # slider de opacidad.
        if native_glass.glass_potential():
            self._apply_native_glass_mode(True)
            if self.isVisible():
                if self._glass_backend == "painted":
                    QTimer.singleShot(0, self, self._install_native_glass)
                else:
                    native_glass.set_glass_tint(
                        self, 0.08 + 0.5 * opacity)
        else:
            self._apply_native_glass_mode(False)

    def set_accent(self, value, persist=True):
        self.settings.accent = value
        self.header_title.setText(f'ARCHIV<span style="color:{value}">A</span>')
        cabinet = self.drop_zone.cabinet
        cabinet.accent = QColor(value)
        self._chip_shadow.setColor(QColor(value))
        cabinet._light_cache.clear()
        cabinet._dust_sprite_cache = None
        cabinet.update()
        for button in self.findChildren(AnimatedButton):
            color = QColor(value)
            color.setAlpha(button._shadow.color().alpha())
            button._shadow.setColor(color)
            button.update()
        if persist:
            self._accent_timer.start(180)

    def _apply_reduce_animations(self) -> None:
        reduce = self.settings.reduce_animations
        central = self.centralWidget()
        if isinstance(central, BackgroundWidget):
            central.set_reduce_animations(reduce)
        self.drop_zone.cabinet.set_reduce_animations(reduce)
        self.mode_control.set_reduce_animations(reduce)
        for button in self.findChildren(AnimatedButton):
            button.set_reduce_animations(reduce)
        if reduce:
            self.finish_row_animations()
            self._status_effect.setEnabled(False)
            self._status_effect.setOpacity(1.0)
            self._chip_shadow.setEnabled(False)

    def open_settings(self) -> None:
        dialog = SettingsDialog(self)
        self._settings_dialog = dialog
        dialog.finished.connect(self._on_settings_closed)
        dialog.open()

    def _on_settings_closed(self, _code: int) -> None:
        if self._settings_dialog is not None:
            self._settings_dialog.deleteLater()
            self._settings_dialog = None

    def reset_folder_defaults(self) -> None:
        """Carpetas/destino a defecto: Escritorio+Descargas, sin destino."""
        from .app_settings import default_search_folders
        self.set_search_folders(default_search_folders())
        self.set_destination("")

    def reset_settings(self) -> None:
        """Restablecer configuración a valores por defecto (persistido)."""
        self.settings = self.settings_store.reset()
        self.set_accent(self.settings.accent, False)
        native_glass.update_material(self, self.settings)
        self.set_search_folders(list(self.settings.search_folders),
                                save=False)
        self.set_destination(self.settings.destination, save=False)
        self.delete_original_checkbox.setChecked(False)
        self.mode_control.set_mode("copy", animate=False)
        self._on_mode_changed("copy")
        self._apply_appearance()
        self._apply_reduce_animations()
        self._update_ambient()

    def set_search_folders(self, folders: list[str],
                           save: bool = True) -> None:
        self.search_folders = []
        self.folders_list.clear()
        for folder in folders:
            self.add_search_folder(folder, save=False)
        if save:
            self._save_folders()

    def _save_folders(self) -> None:
        if self._preview_ready and self.settings.search_folders != self.search_folders:
            self._on_project_chosen(self.drop_zone.project_path)
        self.settings.search_folders = list(self.search_folders)
        self.settings.destination = self._dest_path
        self.settings_store.save(self.settings)


    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._update_ambient()
        if self._mac_chrome:
            native_glass.hide_title(self)
        if self._native_glass and self._glass_backend == "painted":
            # Tras mostrar: ya existe el NSWindow/HWND nativo.
            QTimer.singleShot(0, self, self._install_native_glass)

    def _install_native_glass(self) -> None:
        result = native_glass.apply_native_glass(
            self, radius=GLASS_MAIN_RADIUS,
            tint_alpha=0.08 + 0.5 * (self.settings.glass_opacity / 100),
            enabled=self.settings.window_mode == "glass")
        self._glass_backend = result.backend
        self.centralWidget().update()
        if not result.applied:
            # Fallback honesto: vuelve el cristal pintado cálido.
            self._apply_native_glass_mode(False)

    def hideEvent(self, event):  # noqa: N802
        self._set_ambient_active(False)
        super().hideEvent(event)

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() == event.Type.WindowStateChange:
            self._update_ambient()

    def _on_application_state(self, state) -> None:
        self._update_ambient()

    def _update_ambient(self) -> None:
        active = (self.isVisible() and not self.isMinimized()
                  and QApplication.applicationState()
                  == Qt.ApplicationState.ApplicationActive)
        self._set_ambient_active(active)

    def _set_ambient_active(self, active: bool) -> None:
        """Respiros solo con la ventana visible y activa (ahorra CPU)."""
        if self.settings.reduce_animations:
            active = False
        central = self.centralWidget()
        if isinstance(central, BackgroundWidget):
            central.set_ambient_active(active)
        if hasattr(self, "drop_zone"):
            self.drop_zone.cabinet.set_ambient_active(active)

    @property
    def ambient_active(self) -> bool:
        central = self.centralWidget()
        return bool(isinstance(central, BackgroundWidget)
                    and central.ambient_active)

    def _build_header(self) -> QHBoxLayout:
        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setContentsMargins(10, 0, 0, 0)
        titles.setSpacing(3)
        title = QLabel(
            f'ARCHIV<span style="color:{ORANGE}">A</span>')
        title.setObjectName("titulo")
        self.header_title = title
        titles.addWidget(title)
        subtitle = QLabel("DaVinci Resolve · Premiere · After Effects")
        subtitle.setObjectName("subtitulo")
        self.header_subtitle = subtitle
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)
        self.help_button = AnimatedButton("Ayuda")
        menu = QMenu(self)
        menu.addAction("Cómo organizar un proyecto", self._guide)
        menu.addAction("Buscar actualizaciones…", lambda: updates.check(self))
        self.auto_updates = menu.addAction("Avisar al iniciar")
        self.auto_updates.setCheckable(True)
        prefs = self.settings_store.qsettings
        self.auto_updates.setChecked(prefs.value("updates/check", False, type=bool))
        self.auto_updates.toggled.connect(lambda active: prefs.setValue("updates/check", active))
        self.help_button.setMenu(menu)
        self.help_button.setFixedHeight(32)
        self.settings_button = AnimatedButton("⚙")
        self.settings_button.setFixedSize(40, 32)
        self.settings_button.setStyleSheet("font-size:18px; padding:1px;")
        self.settings_button.setToolTip("Configuración")
        self.settings_button.setAccessibleName("Configuración")
        self.settings_button.clicked.connect(self.open_settings)
        return header

    def _build_left_column(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setSpacing(14)

        self.drop_zone = DropZone()
        self.drop_zone.setFixedWidth(296)
        self.drop_zone.project_chosen.connect(self._on_project_chosen)
        for badge in self.drop_zone.cabinet.badge_buttons:
            badge.clicked.connect(
                lambda _=False, t=badge.toolTip(): self._set_status(
                    f"Formato soportado: {t}"))
        column.addWidget(self.drop_zone)

        search_panel = GlassFrame(radius=GLASS_PANEL_RADIUS)
        search_panel.setObjectName("panel")
        search_panel.setFixedWidth(296)
        search_layout = QVBoxLayout(search_panel)
        search_layout.setContentsMargins(10, 6, 10, 6)
        search_layout.setSpacing(8)
        search_layout.addWidget(self._label("Buscar archivos en"))
        self.folders_list = QListWidget()
        self.folders_list.setAccessibleName("Carpetas de búsqueda")
        self.folders_list.setFixedHeight(64)
        self.folders_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.folders_list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.folders_list.viewport().setAutoFillBackground(False)
        search_layout.addWidget(self.folders_list)
        folder_buttons = QHBoxLayout()
        add_button = AnimatedButton("+ Añadir carpeta")
        add_button.setFixedHeight(32)
        add_button.clicked.connect(self._add_folder)
        remove_button = AnimatedButton("Quitar")
        remove_button.setFixedHeight(32)
        remove_button.clicked.connect(self._remove_folder)
        folder_buttons.addWidget(add_button)
        folder_buttons.addWidget(remove_button)
        search_layout.addLayout(folder_buttons)
        column.addWidget(search_panel)

        dest_panel = GlassFrame(radius=GLASS_PANEL_RADIUS)
        dest_panel.setObjectName("panel")
        dest_panel.setFixedWidth(296)
        dest_layout = QVBoxLayout(dest_panel)
        dest_layout.setContentsMargins(10, 6, 10, 6)
        dest_layout.setSpacing(8)
        dest_layout.addWidget(self._label("Carpeta de destino"))
        dest_row = QHBoxLayout()
        self.dest_label = ElidedLabel(
            "Sin elegir todavía", mode=Qt.TextElideMode.ElideMiddle,
            smart_path=True)
        self.dest_label.setObjectName("subtitulo")
        self.dest_label.setFixedHeight(20)
        dest_row.addWidget(self.dest_label, stretch=1)
        dest_button = AnimatedButton("Elegir…")
        dest_button.setFixedHeight(32)
        dest_button.clicked.connect(self._choose_dest)
        dest_row.addWidget(dest_button)
        dest_layout.addLayout(dest_row)
        self.destination_panel = dest_panel
        column.addStretch(1)
        self._dest_path = ""
        return column

    def _build_right_column(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setSpacing(16)   # misma rejilla que la columna izquierda

        actions = QHBoxLayout()
        actions.setSpacing(12)
        self.analyze_button = AnimatedButton("Analizar")
        self.analyze_button.setObjectName("analizar")
        self.analyze_button.setFixedHeight(36)
        self.analyze_button.clicked.connect(self._preview)
        actions.addWidget(self.analyze_button)

        self.mode_control = SegmentedControl()
        self.mode_control.mode_changed.connect(self._on_mode_changed)
        actions.addWidget(self.mode_control)

        self.organize_button = AnimatedButton(
            "Copiar proyecto", glow_strength=34)
        self.organize_button.setObjectName("cta")
        self.organize_button.setFixedHeight(36)
        self.organize_button.setEnabled(False)
        self.organize_button.clicked.connect(self._organize)
        actions.addStretch(1)
        self.organize_button.setMinimumWidth(155)
        actions.addWidget(self.organize_button)
        self.summary_label = QLabel("sin analizar")
        self.summary_label.setObjectName("chip")
        self._chip_shadow = QGraphicsDropShadowEffect(self.summary_label)
        self._chip_shadow.setOffset(0, 0)
        self._chip_shadow.setBlurRadius(0)
        chip_color = QColor(255, 138, 61)
        chip_color.setAlpha(0)
        self._chip_shadow.setColor(chip_color)
        self._chip_shadow.setEnabled(False)
        self.summary_label.setGraphicsEffect(self._chip_shadow)
        self.results_header = QHBoxLayout()
        column.addLayout(self.results_header)

        # Casilla opcional, desmarcada por defecto: solo el proyecto
        # original (no los medios) y solo en modo Copiar.
        self.delete_original_checkbox = QCheckBox(
            "Enviar solo el proyecto original a la papelera al terminar")
        self.delete_original_checkbox.setChecked(False)
        self.delete_original_checkbox.setCursor(
            Qt.CursorShape.PointingHandCursor)
        self.delete_original_checkbox.setToolTip(
            "Solo aplica al archivo de proyecto original, no a los medios. "
            "Se enviará a la papelera del sistema únicamente después de "
            "organizar y verificar con éxito. En modo Mover no aplica: "
            "el original ya se traslada.")
        self.delete_original_checkbox.setMinimumHeight(30)


        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("finder")
        self.search.setAccessibleName("Buscar en los resultados")
        self.search.setPlaceholderText("Buscar archivo, categoría o ruta")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedHeight(38)
        self.issues = AnimatedButton("Por revisar")
        self.issues.setToolTip("Mostrar solo faltantes y coincidencias ambiguas")
        self.issues.setCheckable(True)
        self.issues.setFixedHeight(38)
        self.filter_timer = QTimer(self)
        self.filter_timer.setSingleShot(True)
        self.filter_timer.timeout.connect(self._filter)
        self.search.textChanged.connect(lambda: self.filter_timer.start(120))
        self.issues.toggled.connect(self._filter)
        tools.addWidget(self.search, 1)
        tools.addWidget(self.issues)
        column.addLayout(tools)
        self.table = QTableWidget(0, 4)
        self.table.setAccessibleName("Recursos del proyecto")
        self.empty = QLabel(self.table.viewport())
        self.empty.setObjectName("empty")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        empty_layout = QVBoxLayout(self.table.viewport())
        empty_layout.addWidget(self.empty)
        self._filter()
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.setHorizontalHeaderLabels(
            ["Estado", "Tipo", "Archivo", "Ubicación"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.table.setWordWrap(False)
        self.table.viewport().setAutoFillBackground(False)
        self.table.setShowGrid(False)
        header = self.table.horizontalHeader()
        for col, width in ((0, 130), (1, 118), (2, 178)):
            header.setSectionResizeMode(
                col, QHeaderView.ResizeMode.Interactive)
            header.resizeSection(col, width)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        column.addWidget(self.table, stretch=1)
        self.repair = AnimatedButton("Reparar enlaces")
        self.repair.setObjectName("repair")
        self.repair.setToolTip("Crear una copia enlazada junto al .drp sin mover los medios")
        self.repair.clicked.connect(self._repair)
        self.repair.hide()
        self.results_header.insertWidget(0, self.summary_label, 1)
        self.summary_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.summary_label.setWordWrap(True)
        self.results_header.addWidget(self.repair)
        column.addWidget(self.delete_original_checkbox)
        column.addLayout(actions)
        return column

    @staticmethod
    def _label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("etiqueta")
        return label

    # ------------------------------------------------------------ animación
    def _set_status(self, text: str, animate: bool = True) -> None:
        self.status_label.setText(text)
        if not animate or self.settings.reduce_animations:
            self._status_effect.setOpacity(1.0)
            self._status_effect.setEnabled(False)
            return
        if self._status_anim is not None:
            self._status_anim.stop()
            self._status_anim.deleteLater()
        self._status_effect.setEnabled(True)
        self._status_effect.setOpacity(0.25)
        anim = QPropertyAnimation(self._status_effect, b"opacity", self)
        anim.setDuration(260)
        anim.setStartValue(0.25)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(
            lambda: self._status_effect.setEnabled(False))
        self._status_anim = anim
        anim.start()

    def _pulse_chip(self) -> None:
        if self.settings.reduce_animations:
            return
        anim = QVariantAnimation(self)
        anim.setDuration(620)
        anim.setKeyValueAt(0.0, 0.0)
        anim.setKeyValueAt(0.35, 1.0)
        anim.setKeyValueAt(1.0, 0.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._chip_shadow.setEnabled(True)

        def apply(value):
            self._chip_shadow.setBlurRadius(20 * float(value))
            color = self._chip_shadow.color()
            color.setAlpha(int(200 * float(value)))
            self._chip_shadow.setColor(color)
        anim.valueChanged.connect(apply)
        anim.finished.connect(
            lambda: self._chip_shadow.setEnabled(False))
        self._chip_anim = anim
        anim.start()

    # -------------------------------------------------------------- estado
    @property
    def mode(self) -> str:
        return self.mode_control.mode

    def _on_mode_changed(self, mode: str) -> None:
        # En Mover el proyecto original ya se traslada: la casilla no
        # aplica, se desmarca y se deshabilita.
        if mode == "move":
            self.delete_original_checkbox.setChecked(False)
        self.delete_original_checkbox.setEnabled(mode == "copy")
        self.organize_button.setText(
            "Mover proyecto" if mode == "move"
            else "Copiar proyecto")
        self._set_status(
            "Modo MOVER: los originales saldrán de su ubicación actual y "
            "quedarán solo en la estructura organizada (con confirmación "
            "y deshacer)." if mode == "move" else
            "Modo COPIAR: tus archivos originales quedan intactos.")

    def _on_project_chosen(self, _path: str) -> None:
        self._last_assets = []
        self._reviewed = None
        self.repair.hide()
        self.search.clear()
        self.issues.setChecked(False)
        self._preview_ready = False
        self._populate([], False)
        self.organize_button.setEnabled(False)
        self.summary_label.setText("sin analizar")
        self._set_status(
            "Proyecto cargado. Añade carpetas de búsqueda si quieres y "
            "pulsa «Analizar».")

    def _add_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, "Carpeta donde buscar faltantes")
        if path:
            self.add_search_folder(path)

    def add_search_folder(self, path: str, save: bool = True) -> None:
        if path not in self.search_folders:
            self.search_folders.append(path)
            item = QListWidgetItem(summarize_path(path))
            item.setToolTip(path)
            item.setData(Qt.ItemDataRole.UserRole, path)
            self.folders_list.addItem(item)
            if save:
                self._save_folders()

    def _remove_folder(self) -> None:
        row = self.folders_list.currentRow()
        if row >= 0:
            self.folders_list.takeItem(row)
            del self.search_folders[row]
            self._save_folders()

    def _choose_dest(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Carpeta destino")
        if path:
            self.set_destination(path)

    def set_destination(self, path: str, save: bool = True) -> None:
        self._dest_path = path
        if path:
            self.dest_label.set_full_text(path, tooltip=path)
        else:
            self.dest_label.set_full_text("Sin elegir todavía")
        if save:
            self._save_folders()

    # ------------------------------------------------------------- acciones
    def _theme(self, scheme=None):
        if scheme is not None:
            self._light = scheme == Qt.ColorScheme.Light
        self._style_material()
        self.centralWidget().update()
        if self.table.rowCount():
            self._populate(self._rows, False)

    def _guide(self):
        mod = "⌘" if sys.platform == "darwin" else "Ctrl+"
        QMessageBox.information(self, "Archiva " + VERSION,
            "1. Abre un proyecto y revisa las carpetas de búsqueda.\n"
            "2. Analiza y usa Por revisar para detectar faltantes o duplicados. Un filtro solo cambia la vista.\n"
            "3. Elige destino y copia. Abre la copia en el editor antes de retirar originales. Los .aep requieren reenlace manual.\n\n"
            f"{mod}O   Abrir     {mod}F   Buscar     {mod}↵   Analizar     Esc   Cancelar análisis\n"
            "Las consultas opcionales de versión se realizan en GitHub.")

    def _filter(self):
        query = self.search.text().casefold().strip()
        count = 0
        for i, row in enumerate(getattr(self, "_rows", [])):
            visible = (not self.issues.isChecked() or row[0] in ("faltante", "ambiguo")) and (
                not query or query in " ".join(map(str, row)).casefold()
                or query in CATEGORY_LABELS.get(row[1], "").casefold())
            self.table.setRowHidden(i, not visible)
            count += visible
        self.empty.setVisible(not count)
        if not count:
            self.empty.setText("Sin coincidencias. Ajusta la búsqueda o el filtro." if query or self.issues.isChecked()
                               else "No se detectaron recursos. Revisa el proyecto en tu editor." if self._preview_ready
                               else "Abre o arrastra un proyecto al archivador.\nPulsa Analizar para revisar sus archivos.")

    def _escape(self):
        if self.cancel_button.isVisible():
            self._cancel.set()
            self.cancel_button.setEnabled(False)
            self._set_status("Cancelando el análisis…", False)
        elif not self._busy:
            self.search.clear()
            self.issues.setChecked(False)

    def closeEvent(self, event):
        if self._accent_timer.isActive():
            self._accent_timer.stop()
            self.settings_store.save(self.settings)
        if self._thread is not None or self._completion_pending:
            event.ignore()
            self._set_status("Espera a que termine la operación antes de cerrar.", False)
        else:
            super().closeEvent(event)

    def _validated_project(self) -> str | None:
        project = self.drop_zone.project_path
        if not project or not Path(project).is_file():
            QMessageBox.warning(
                self, "Falta el proyecto",
                "Arrastra o elige primero un archivo de proyecto válido "
                "(.drp, .prproj, .aep o .aepx).")
            return None
        return project

    def _set_busy(self, busy: bool) -> None:
        self.repair.setEnabled(not busy and self._preview_ready)
        self._busy = busy
        self.sidebar.setEnabled(not busy)
        self.destination_panel.setEnabled(not busy)
        self.settings_button.setEnabled(not busy)
        self.help_button.setEnabled(not busy)
        if not busy:
            self.cancel_button.hide()
        idle = not busy and not self._completion_pending
        self.analyze_button.setEnabled(idle)
        self.mode_control.setEnabled(idle)
        self.delete_original_checkbox.setEnabled(
            idle and self.mode == "copy")
        self.organize_button.setEnabled(idle and self._preview_ready)
        self.progress_bar.setVisible(busy)

    def _run_async(self, fn, args, kwargs, done) -> None:
        if self._busy or self._thread is not None:
            return  # ya hay un trabajo en curso; no pisar referencias
        self._set_busy(True)
        status = {repair_drp: "Reparando enlaces…", organize: "Recopilando y verificando archivos…"}
        self._set_status(status.get(fn, "Analizando el proyecto…"))
        self._pending_done = done
        self._job_settled = False
        thread = QThread(self)
        worker = Worker(fn, *args, **kwargs)
        self._thread = thread
        self._worker = worker
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        # IMPORTANTE: conectar a métodos de la ventana (QObject del hilo
        # GUI) para que Qt entregue las señales en el hilo principal.
        # Un closure sin contexto se ejecuta en el hilo trabajador, y
        # tocar widgets/animaciones/diálogos desde ahí es justo lo que
        # cerraba la app en macOS al finalizar.
        worker.progress.connect(self._progress)
        worker.finished.connect(self._on_worker_finished)
        worker.failed.connect(self._on_worker_failed)
        thread.finished.connect(self._on_thread_finished)
        thread.start()

    def _progress(self, message):
        if self._busy and not self._cancel.is_set():
            self._set_status(message, False)

    def _settle_job(self) -> None:
        """Restaura la UI una sola vez, sin wait() bloqueante.

        El hilo se apaga con quit() y se limpia en thread.finished.
        """
        if self._job_settled:
            return
        self._job_settled = True
        self._set_busy(False)
        if self._thread is not None:
            self._thread.quit()

    def _on_worker_finished(self, result) -> None:
        self._settle_job()
        done, self._pending_done = self._pending_done, None
        if done is not None:
            done(result)

    def _on_worker_failed(self, message: str) -> None:
        self._settle_job()
        self._pending_done = None
        self._set_status("No se pudo completar la operación. Revisa el mensaje y vuelve a intentarlo.")
        show_error_dialog(message, parent=self)

    def _on_thread_finished(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        if self._thread is not None:
            self._thread.deleteLater()
            self._thread = None

    def _repair(self):
        project = self._validated_project()
        if not project or self._busy or not self._preview_ready:
            return
        def done(result):
            out, note, pending = result
            self._set_status("Copia creada junto al proyecto original.")
            message = f"{note}\n\nImporta esta copia en Resolve\n{out.name}"
            if pending:
                message += f"\n\nRecursos sin resolver: {pending}. Revisa las carpetas de búsqueda."
            QMessageBox.information(self, "Reparación de enlaces", message)
        self._run_async(repair_drp, (project, list(self._last_assets)), {}, done)

    def _preview(self) -> None:
        project = self._validated_project()
        if not project:
            return
        folders = list(self.search_folders)

        def done(payload):
            assets, info = payload
            if self._cancel.is_set():
                self._set_status("Análisis cancelado. Puedes volver a intentarlo.")
                return
            self._preview_ready = True
            self._last_assets = list(assets)
            self._reviewed = review_snapshot(assets)
            self.repair.setEnabled(True)
            self.repair.setVisible(Path(project).suffix.lower() == ".drp")
            self._show_assets(assets)

            self.organize_button.setEnabled(True)
            self._update_summary(info)
            if not self.settings.reduce_animations:
                # Rebote suave del cajón al terminar de analizar.
                self.drop_zone.cabinet.animate_to(0.82, duration=180)
                QTimer.singleShot(190, self, self._cabinet_bounce_back)
            verbo = "mover" if self.mode == "move" else "copiar"
            if self.repair.isVisible():
                self._set_status("La copia se enlaza automáticamente. Para corregir un .drp anterior, elige Reparar enlaces.")
            else:
                self._set_status(f"Revisa los recursos y elige dónde {verbo} el proyecto.")

        self._cancel.clear()
        self.cancel_button.setEnabled(True)
        self.cancel_button.show()
        self._preview_ready = False
        self.repair.hide()
        def preview_job(project, folders, progress, cancelled):
            assets = analyze(project, folders, progress=progress, cancelled=cancelled)
            return assets, {} if cancelled() else summary(assets)
        self._run_async(preview_job, (project, folders),
                        {"cancelled": self._cancel.is_set}, done)

    def _cabinet_bounce_back(self) -> None:
        self.drop_zone.cabinet.animate_to(
            1.0, duration=380, easing=QEasingCurve.Type.OutBack)

    def _confirmation_text(self) -> tuple[str, str]:
        """(título, cuerpo) de la confirmación según el modo elegido."""
        if self.mode == "move":
            return (
                "Confirmar: MOVER archivos",
                "Se MOVERÁN los archivos localizados a la carpeta destino "
                "con la estructura organizada.\n\n"
                "⚠️ Los originales SALDRÁN de su ubicación actual y "
                "quedarán solo en la estructura organizada.\n\n"
                "Primero se copia y verifica todo, se genera el único "
                "proyecto reenlazado con su nombre original y solo al "
                "final se retiran los originales. "
                "Podrás deshacerlo con el manifest, que devuelve cada "
                "archivo a su sitio.\n\n"
                "¿Seguro que quieres MOVER (no copiar)?")
        body = (
            "Se COPIARÁN los archivos localizados a la carpeta destino "
            "con la estructura organizada. En 001 Proyecto quedará un "
            "solo proyecto con su nombre original, reenlazado a las "
            "rutas nuevas cuando sea posible.")
        if self.delete_original_checkbox.isChecked():
            project = self.drop_zone.project_path
            body += (
                f"\n\n⚠️ Además, al terminar y verificar con éxito, el "
                f"proyecto original se enviará a la papelera del sistema "
                f"desde su carpeta de origen:\n{project}\n"
                f"Los medios originales no se tocan.")
        else:
            body += "\n\nTus archivos originales quedan intactos."
        body += "\n\n¿Continuar?"
        return ("Confirmar organización", body)

    def _needs_confirmation(self, mode: str,
                            delete_original: bool) -> bool:
        """Confirmaciones de Seguridad, independientes entre sí."""
        if mode == "move":
            return self.settings.confirm_move
        if delete_original:
            return self.settings.confirm_trash
        return False

    def _organize(self) -> None:
        project = self._validated_project()
        if not project:
            return
        if not self._dest_path:
            QMessageBox.warning(self, "Falta el destino",
                                "Elige la carpeta destino primero.")
            return
        mode = self.mode
        delete_original = (mode == "copy"
                           and self.delete_original_checkbox.isChecked())
        if self._needs_confirmation(mode, delete_original):
            title, body = self._confirmation_text()
            answer = QMessageBox.question(self, title, body)
            if answer != QMessageBox.StandardButton.Yes:
                return
        ambiguous = [a for a in self._last_assets
                     if a.status == "ambiguo" and a.candidates]
        if self.settings.ambiguous_mode == "ask" and ambiguous:
            # Preguntar uno por uno, sin bloquear el hilo GUI (open()).
            self._ask_ambiguous(
                ambiguous, {},
                lambda choices: self._start_organize(
                    project, mode, delete_original, choices))
            return
        self._start_organize(project, mode, delete_original, {})

    def _ask_ambiguous(self, pending: list, choices: dict,
                       on_done) -> None:
        """Cadena de diálogos por ambiguo; cancelar = no organizar."""
        if not pending:
            on_done(choices)
            return
        asset, rest = pending[0], pending[1:]
        dialog = AmbiguousChoiceDialog(
            asset, parent=self,
            translucent=(self.settings.window_mode == "glass"
                         and native_glass.glass_potential()),
            glass_opacity=self.settings.glass_opacity / 100)
        self._ambiguous_dialog = dialog

        def finished(code: int) -> None:
            self._ambiguous_dialog = None
            dialog.deleteLater()
            if code != QDialog.DialogCode.Accepted:
                self._set_status(
                    "Organización cancelada: no se tocó ningún archivo.")
                return
            choices[asset.original_path] = dialog.chosen_path
            self._ask_ambiguous(rest, choices, on_done)

        dialog.finished.connect(finished)
        dialog.open()

    def _start_organize(self, project: str, mode: str,
                        delete_original: bool, choices: dict) -> None:
        folders = list(self.search_folders)
        dest = self._dest_path

        def done(result):
            self._completion_pending = True
            self._set_busy(False)   # botones apagados hasta Continuar
            self._show_plan(result)
            self.finish_row_animations()
            self._update_summary(result["resumen"])
            self.drop_zone.cabinet.celebrate()   # ORDENADO + cierre animado
            verbo = "movieron" if mode == "move" else "copiaron"
            self._set_status(
                f"¡Listo! Ya se {verbo} tus archivos en "
                f"{(result.get('plan') or {}).get('destino', dest)}")
            if result.get("parcial"):
                self._set_status("Operación parcial. Revisa el registro antes de continuar.")
            self._pending_result = (result, mode)
            # Esperar a que la celebración del cajón se asiente antes de
            # mostrar el diálogo: nada de modal nativo compitiendo con
            # animaciones/efectos (sospechoso del cierre en macOS).
            QTimer.singleShot(
                80 if self.settings.reduce_animations else 950,
                self, self._show_completion_dialog)

        self._run_async(organize, (project, dest, folders),
                        {"apply": True, "mode": mode,
                         "delete_original_project": delete_original,
                         "reviewed": self._reviewed,
                         "ambiguous_choices": choices}, done)

    def _show_completion_dialog(self) -> None:
        result, mode = self._pending_result
        dialog = CompletionDialog(
            result, mode, parent=self,
            translucent=(self.settings.window_mode == "glass"
                         and native_glass.glass_potential()),
            glass_opacity=self.settings.glass_opacity / 100)
        self._completion_dialog = dialog
        dialog.finished.connect(self._on_completion_closed)
        dialog.open()   # modal sin bucle anidado (no exec())

    def _on_completion_closed(self, _code: int) -> None:
        if self._completion_dialog is not None:
            self._completion_dialog.deleteLater()
            self._completion_dialog = None
        self.reset_to_initial_state()

    def reset_to_initial_state(self) -> None:
        """Vuelve al estado inicial para organizar otro proyecto.

        Conserva carpetas de búsqueda y carpeta destino; el modo regresa
        a Copiar por seguridad (nunca dejar Mover armado sin proyecto).
        """
        self._completion_pending = False
        self._last_assets = []
        self._reviewed = None
        self.finish_row_animations()
        self._preview_ready = False
        self.repair.hide()
        self.search.clear()
        self.issues.setChecked(False)
        self._populate([], False)
        self.drop_zone.clear_project()
        self.delete_original_checkbox.setChecked(False)
        self.delete_original_checkbox.setEnabled(True)
        self.mode_control.set_mode("copy", animate=False)
        self.organize_button.setText("Copiar proyecto")
        self.organize_button.setEnabled(False)
        self.analyze_button.setEnabled(True)
        self.mode_control.setEnabled(True)
        self.progress_bar.hide()
        self.summary_label.setText("sin analizar")
        self._set_status(INITIAL_STATUS)

    # ------------------------------------------------------------ resultados
    def _update_summary(self, info: dict) -> None:
        counts = info.get("por_estado", {})
        parts = [f"{info.get('total', 0)} archivos"]
        listos = counts.get("encontrado", 0) + counts.get("localizado", 0)
        if listos:
            parts.append(f"{listos} listos")
        for status in ("ambiguo", "faltante"):
            if counts.get(status):
                parts.append(f"{counts[status]} {status}")
        self.summary_label.setText("  ·  ".join(parts))
        self._pulse_chip()

    def _add_row(self, status: str, category: str, name: str,
                 detail: str) -> list[tuple[QTableWidgetItem, QColor]]:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setRowHeight(row, 34)
        color, label = STATUS_STYLE.get(status, (MUTED, status))
        status_item = QTableWidgetItem(f"●  {label}")
        status_item.setFont(app_font(10.5, weight=700))
        category_item = QTableWidgetItem(
            CATEGORY_LABELS.get(category, category))
        category_item.setFont(app_font(11))
        name_item = QTableWidgetItem(name)
        name_item.setFont(app_font(11.5, weight=600))
        name_item.setToolTip(name)
        detail_item = QTableWidgetItem(detail)
        detail_item.setFont(app_font(10.5))
        detail_item.setToolTip(detail)
        colored = [
            (status_item, QColor(color)),
            (category_item, QColor(MUTED)),
            (name_item, QColor(TEXT)),
            (detail_item, QColor(MUTED)),
        ]
        if self._light:
            ink = {GREEN: "#00603b", RED: "#aa2420", AMBER: "#824500", ORANGE: "#9e4200"}
            colored = [(item, QColor(ink.get(color, "#493a30") if i == 0 else
                                      "#251f1a" if i == 2 else "#584a40"))
                       for i, (item, _) in enumerate(colored)]
        for column, (item, base) in enumerate(colored):
            item.setForeground(base)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, column, item)
        return colored

    def _populate(self, rows: list[tuple], animate: bool = True) -> None:
        """Rellena la tabla; las filas entran con fade/slide escalonado.

        Una sola QVariantAnimation mueve todas las filas (antes: una
        animación y un temporizador por fila) y el llenado agrupa los
        repintados con setUpdatesEnabled.
        """
        self.finish_row_animations()
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(0)
            colored_rows = [self._add_row(*row) for row in rows]
        finally:
            self.table.setUpdatesEnabled(True)
        self._rows = rows
        self._filter()
        self._row_anim_data = colored_rows if len(rows) <= 24 else []
        if len(rows) > 24:
            return
        if not animate or not colored_rows or \
                self.settings.reduce_animations:
            return
        stagger_ms, row_ms = 4, 180
        for row, colored in enumerate(colored_rows):
            self.table.setRowHeight(row, 10)
            for item, base in colored:
                faded = QColor(base)
                faded.setAlpha(0)
                item.setForeground(faded)
        anim = QVariantAnimation(self)
        anim.setDuration(row_ms + stagger_ms * (len(colored_rows) - 1))
        anim.setStartValue(0.0)
        anim.setEndValue(float(anim.duration()))
        anim.setEasingCurve(QEasingCurve.Type.Linear)

        def apply(value):
            elapsed = float(value)
            for row, colored in enumerate(colored_rows):
                local = (elapsed - row * stagger_ms) / row_ms
                v = max(0.0, min(1.0, local))
                v = 1 - (1 - v) ** 3        # OutCubic por fila
                if row < self.table.rowCount():
                    self.table.setRowHeight(row, int(10 + 24 * v))
                for item, base in colored:
                    color = QColor(base)
                    color.setAlpha(int(255 * v))
                    item.setForeground(color)
        anim.valueChanged.connect(apply)
        self._row_anims = [anim]
        anim.start()

    def finish_row_animations(self) -> None:
        """Deja las filas en su estado final, sin animaciones vivas."""
        for anim in self._row_anims:
            anim.setCurrentTime(anim.duration())
            anim.stop()
            anim.deleteLater()
        self._row_anims = []
        for row, colored in enumerate(self._row_anim_data):
            if row < self.table.rowCount():
                self.table.setRowHeight(row, 34)
            for item, base in colored:
                item.setForeground(QColor(base))

    def _show_assets(self, assets) -> None:
        rows = []
        for asset in assets:
            detail = asset.found_path or asset.original_path
            if asset.candidates:
                detail = "Ambiguo: " + " | ".join(asset.candidates)
            rows.append((asset.status, asset.category, asset.name, detail))
        self._populate(rows)

    def _show_plan(self, result: dict) -> None:
        entries = result.get("archivos", [])
        rows = [(entries[i]["estado"] if i < len(entries) else item["status"],
                 item["category"], item["name"], item["destination"])
                for i, item in enumerate(result["plan"]["archivos"])]
        self._populate(rows)

    # ----------------------------------------------------------------- demo
    def load_demo_data(self) -> None:
        """Datos de ejemplo para captura/documentación (no toca disco)."""
        self.drop_zone.set_project("~/Proyectos/TikTok Restaurantes.drp",
                                   animate=False)
        self.add_search_folder("~/Desktop")
        self.add_search_folder("~/Downloads")
        self.set_destination("~/ProyectosOrdenados")
        rows = [
            ("encontrado", "video", "A_camara1.mp4",
             "003 Recursos/Video/A_camara1.mp4"),
            ("localizado", "audio", "musica_fondo.wav",
             "~/Downloads/musica_fondo.wav → 003 Recursos/Audio"),
            ("encontrado", "imagenes", "portada.jpg",
             "003 Recursos/Imagenes/portada.jpg"),
            ("ambiguo", "imagenes", "logo.png",
             "Ambiguo: ~/Desktop/logo.png | ~/Downloads/logo.png"),
            ("encontrado", "fx", "glow.fxpreset", "004 FX/glow.fxpreset"),
            ("faltante", "fx", "transicion.mov", "No se localizó"),
            ("encontrado", "fuentes_luts", "teal_orange.cube",
             "005 Fuentes_y_LUTs/teal_orange.cube"),
            ("encontrado", "entregables", "tiktok_final.mp4",
             "002 Entregables/tiktok_final.mp4"),
        ]
        self._populate(rows, animate=False)
        self._preview_ready = True
        self.organize_button.setEnabled(True)
        self.repair.show()
        self.summary_label.setText(
            "8 archivos · 6 listos · 1 ambiguo · 1 faltante")
        self._set_status(
            "La copia se enlaza automáticamente. Para corregir un .drp anterior, elige Reparar enlaces.",
            animate=False)


_error_log_file = None


def _install_safety_net() -> None:
    """faulthandler a archivo + excepthook con diálogo propio.

    Si algo truena (incluso nativo), queda rastro en
    ~/archiva-errores.log en vez de morir en silencio.
    """
    global _error_log_file
    try:
        _error_log_file = open(ERROR_LOG_PATH, "a", encoding="utf-8")
        faulthandler.enable(file=_error_log_file)
    except OSError:
        if sys.stderr is not None:
            faulthandler.enable()

    def excepthook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            with open(ERROR_LOG_PATH, "a", encoding="utf-8") as log:
                log.write(text + "\n")
        except OSError:
            pass
        sys.__excepthook__(exc_type, exc, tb)
        if QApplication.instance() is not None:
            show_error_dialog(
                f"{exc_type.__name__}: {exc}\n\n"
                "La app sigue abierta; puedes intentarlo de nuevo.")

    sys.excepthook = excepthook


def main(argv: list[str] | None = None) -> int:
    _install_safety_net()
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("Archiva")
    load_montserrat()
    app.setFont(app_font(13))
    window = MainWindow()
    window.show()
    if app.platformName() == "cocoa":
        window.raise_()
        window.activateWindow()
    def record_start():
        if _error_log_file:
            print(f"Archiva {VERSION} · {app.platformName()} · visible={window.isVisible()} "
                  f"· expuesta={window.windowHandle().isExposed()} · {window._glass_backend}",
                  file=_error_log_file, flush=True)
    QTimer.singleShot(700, window, record_start)
    if argv and "--smoke-test" in argv:
        from .drp import codec
        if codec(codec(b"Archiva", True)) != b"Archiva":
            return 2
        QTimer.singleShot(1200, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
