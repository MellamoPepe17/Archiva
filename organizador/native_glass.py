"""Cristal REAL del sistema operativo (transparencia de verdad).

En macOS 26+ usa ``NSGlassEffectView`` (Liquid Glass de Apple); en
macOS anteriores, ``NSVisualEffectView`` con ``blendingMode`` detrás de
la ventana, que desenfoca lo que haya detrás (otras ventanas, fondo de
pantalla). En Windows 11 pide el backdrop Acrylic/Mica de DWM. En
cualquier otro caso (Linux, falta PyObjC, ``ARCHIVA_GLASS=0`` o
cualquier error) no hace nada y la app sigue con el cristal pintado.

Filosofía: defensivo. ``apply_native_glass`` nunca lanza; devuelve un
``GlassResult`` con el backend usado o la razón del fallback, y lo deja
registrado en ``~/archiva-errores.log``.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

ENV_VAR = "ARCHIVA_GLASS"
LOG_PATH = Path.home() / "archiva-errores.log"

# NSWindowStyleMaskFullSizeContentView
_FULL_SIZE_CONTENT = 1 << 15
# NSView autoresizing: width sizable | height sizable
_AUTORESIZE_W_H = (1 << 1) | (1 << 4)
# NSVisualEffectBlendingModeBehindWindow / NSVisualEffectStateActive
_BLENDING_BEHIND_WINDOW = 0
_STATE_ACTIVE = 1
# Materiales NSVisualEffectMaterial (valores estables de AppKit):
# underWindowBackground=21, hudWindow=13, sidebar=7, popover=6.
_MATERIAL_UNDER_WINDOW = 21
_MATERIAL_HUD = 13


@dataclass(frozen=True)
class GlassResult:
    applied: bool
    backend: str          # liquid-glass|visual-effect|windows-acrylic|
                          # windows-mica|painted
    reason: str = ""


def glass_enabled(env: dict | None = None) -> bool:
    """Interruptor de escape: ARCHIVA_GLASS=0 apaga el cristal nativo."""
    value = (env if env is not None else os.environ).get(ENV_VAR, "1")
    return str(value).strip().lower() not in ("0", "no", "off", "false")


def choose_macos_backend(has_glass_class: bool, enabled: bool = True,
                         platform: str | None = None) -> str:
    """Lógica pura de selección (probable sin Mac)."""
    if not enabled or (platform or sys.platform) != "darwin":
        return "painted"
    return "liquid-glass" if has_glass_class else "visual-effect"


def choose_windows_backend(enabled: bool = True,
                           platform: str | None = None) -> str:
    if not enabled or not (platform or sys.platform).startswith("win"):
        return "painted"
    return "windows-acrylic"


def _log(message: str) -> None:
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as log:
            log.write(f"[native_glass] {message}\n")
    except OSError:
        pass


def mac_native_enabled(env=None):
    """Qt debe conservar la propiedad de NSWindow.contentView en macOS."""
    return glass_enabled(env)


def glass_potential(env: dict | None = None,
                    platform: str | None = None) -> bool:
    """¿Podría haber cristal nativo? (para decidir alfas al pintar).

    En Mac exige que PyObjC sea importable; si no, la interfaz pinta el
    cristal cálido de siempre desde el primer fotograma, sin parpadeo.
    """
    plat = platform or sys.platform
    if not glass_enabled(env):
        return False
    if plat == "darwin":
        if not mac_native_enabled(env):
            return False
        try:
            import AppKit  # noqa: F401  (pyobjc-framework-Cocoa)
            import objc  # noqa: F401
        except Exception:
            return False
        return True
    return plat.startswith("win")


def apply_native_glass(window, radius: float = 32.0,
                       tint_alpha: float = 0.22,
                       enabled: bool = True) -> GlassResult:
    """Instala el cristal nativo detrás del contenido Qt de ``window``.

    ``window`` es un QWidget/QDialog ya mostrado (con winId válido).
    Nunca lanza: ante cualquier problema devuelve backend "painted".
    Con ``enabled=False`` (modo opaco de la configuración) no instala
    nada aunque la plataforma lo soporte.
    """
    if not enabled:
        return GlassResult(False, "painted", "modo opaco (configuración)")
    if not glass_enabled():
        return GlassResult(False, "painted", f"{ENV_VAR}=0")
    try:
        if sys.platform == "darwin":
            if not mac_native_enabled():
                return GlassResult(False, "painted", "ventana administrada por Qt")
            from PySide6.QtGui import QGuiApplication
            if QGuiApplication.platformName() != "cocoa":
                return GlassResult(False, "painted", "sin vista Cocoa")
            return _apply_macos(window, radius, tint_alpha)
        if sys.platform.startswith("win"):
            return _apply_windows(window)
    except Exception as error:  # red de seguridad total
        _log(f"fallback a cristal pintado: {error!r}")
        return GlassResult(False, "painted", repr(error))
    return GlassResult(False, "painted", f"plataforma {sys.platform}")


def set_glass_tint(window, tint_alpha: float) -> bool:
    """Ajusta el tinte del cristal nativo ya instalado (slider en vivo).

    En NSGlassEffectView cambia el tintColor; en NSVisualEffectView y
    Windows no hay tinte equivalente y manda el velo pintado de la GUI.
    Nunca lanza.
    """
    try:
        views = getattr(window, "_archiva_glass_views", None)
        if not views or sys.platform != "darwin":
            return False
        # Qt controla la opacidad. Evitar un segundo tinte gris de AppKit.
        if views[0] is not None:
            _try_set(views[0], "setTintColor_", None)
        return True
    except Exception:
        return False


def remove_native_glass(window) -> bool:
    """Quita el cristal nativo (modo opaco) sin romper la ventana.

    En macOS retira únicamente el fondo de Archiva; en Windows apaga el backdrop de DWM. Nunca lanza.
    """
    try:
        if sys.platform == "darwin":
            return _remove_macos(window)
        if sys.platform.startswith("win"):
            return _remove_windows(window)
    except Exception as error:
        _log(f"no se pudo quitar el cristal nativo: {error!r}")
    return False


def _remove_macos(window) -> bool:
    views = getattr(window, "_archiva_glass_views", None)
    if views:
        views[1].removeFromSuperview()
    window._archiva_native_glass = None
    window._archiva_glass_views = None
    window._archiva_panels = ()
    _log("fondo retirado sin cambiar la vista de Qt")
    return True


def _remove_windows(window) -> bool:
    import ctypes
    hwnd = ctypes.c_void_p(int(window.winId()))
    dwm = ctypes.windll.dwmapi  # type: ignore[attr-defined]
    # DWMWA_SYSTEMBACKDROP_TYPE=38, DWMSBT_NONE=1: sin backdrop.
    attr = ctypes.c_int(1)
    dwm.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(attr),
                              ctypes.sizeof(attr))

    class _Margins(ctypes.Structure):
        _fields_ = [("cxLeftWidth", ctypes.c_int),
                    ("cxRightWidth", ctypes.c_int),
                    ("cyTopHeight", ctypes.c_int),
                    ("cyBottomHeight", ctypes.c_int)]

    dwm.DwmExtendFrameIntoClientArea(
        hwnd, ctypes.byref(_Margins(0, 0, 0, 0)))
    window._archiva_native_glass = None
    _log("backdrop de Windows retirado (modo opaco)")
    return True


# ---------------------------------------------------------------- macOS
def _apply_macos(window, radius: float, tint_alpha: float) -> GlassResult:
    try:
        import objc
        from AppKit import (NSColor, NSView, NSVisualEffectView)
    except Exception as error:
        _log(f"PyObjC no disponible, cristal pintado: {error!r}")
        return GlassResult(False, "painted", "PyObjC no disponible")

    if getattr(window, "_archiva_native_glass", None):
        return GlassResult(True, window._archiva_native_glass, "ya instalado")

    qt_view = objc.objc_object(c_void_p=int(window.winId()))
    ns_window = qt_view.window()
    if ns_window is None:
        return GlassResult(False, "painted", "sin NSWindow todavía")

    from AppKit import NSWorkspace
    workspace = NSWorkspace.sharedWorkspace()
    if workspace.accessibilityDisplayShouldReduceTransparency():
        return GlassResult(False, "painted", "Reducir transparencia")
    host = qt_view.superview()
    if host is None:
        return GlassResult(False, "painted", "sin contenedor de ventana")
    # Qt mantiene contentView y la cadena de eventos. El material se monta
    # como hermano posterior, nunca como padre de la vista de Qt.
    has_glass = _has_class(objc, "NSGlassEffectView")
    backing = NSView.alloc().initWithFrame_(qt_view.frame())
    backing.setAutoresizingMask_(_AUTORESIZE_W_H)
    is_main = hasattr(window, "sidebar")
    size = backing.bounds().size
    panels = []
    # Las coordenadas de AppKit incluyen el área de los semáforos.
    # El contorno, el cristal y el desenfoque comparten un mismo marco.
    for index, (rect, corners, autoresize) in enumerate(
            panel_frames(size.width, size.height, is_main, radius)):
        blur = NSVisualEffectView.alloc().initWithFrame_(rect)
        blur.setState_(_STATE_ACTIVE)
        blur.setMaterial_(_MATERIAL_UNDER_WINDOW)
        blur.setBlendingMode_(_BLENDING_BEHIND_WINDOW)
        blur.setAutoresizingMask_(autoresize)
        blur.setMaskImage_(_rounded_mask(corners))
        backing.addSubview_(blur)
        glass = None
        if has_glass:
            glass = objc.lookUpClass("NSGlassEffectView").alloc().initWithFrame_(rect)
            if index == 0:
                try:
                    from AppKit import NSGlassEffectViewStyleClear
                    glass.setStyle_(NSGlassEffectViewStyleClear)
                except (ImportError, AttributeError):
                    pass
            glass.setCornerRadius_(corners)
            glass.setAutoresizingMask_(autoresize)
            content = NSView.alloc().initWithFrame_(glass.bounds())
            content.setAutoresizingMask_(_AUTORESIZE_W_H)
            glass.setContentView_(content)
            backing.addSubview_(glass)
        from AppKit import NSBox, NSBoxCustom
        rim = NSBox.alloc().initWithFrame_(rect)
        rim.setBoxType_(NSBoxCustom)
        rim.setTitlePosition_(0)
        rim.setBorderType_(1)
        rim.setCornerRadius_(corners)
        rim.setBorderWidth_(0.85)
        rim.setBorderColor_(NSColor.labelColor().colorWithAlphaComponent_(0.23))
        rim.setFillColor_(NSColor.clearColor())
        rim.setAutoresizingMask_(autoresize)
        backing.addSubview_(rim)
        panels.append((blur, glass, rim))
    effect = panels[0][1]
    try:
        ns_window.setOpaque_(False)
        ns_window.setBackgroundColor_(NSColor.clearColor())
        host.addSubview_positioned_relativeTo_(backing, -1, qt_view)
        if backing.window() != ns_window or qt_view.window() != ns_window:
            raise RuntimeError("No se pudo instalar el fondo")
    except Exception:
        backing.removeFromSuperview()
        raise
    backend = choose_macos_backend(effect is not None)
    window._archiva_glass_views = (effect, backing)
    window._archiva_panels = panels
    settings = getattr(window, "settings", None) or getattr(window.parentWidget(), "settings", None)
    update_material(window, settings)
    window._archiva_native_glass = backend
    if effect is not None:
        set_glass_tint(window, tint_alpha)
    _log(f"material activo: {backend} · vista Qt preservada")
    return GlassResult(True, backend)


def _has_class(objc_module, name: str) -> bool:
    try:
        return objc_module.lookUpClass(name) is not None
    except Exception:
        return False


def _try_set(obj, selector: str, value) -> None:
    try:
        getattr(obj, selector)(value)
    except Exception:
        pass


# -------------------------------------------------------------- Windows
def _apply_windows(window) -> GlassResult:
    """Backdrop Acrylic (preferido) o Mica de Windows 11 vía DWM."""
    import ctypes

    hwnd = ctypes.c_void_p(int(window.winId()))
    dwm = ctypes.windll.dwmapi  # type: ignore[attr-defined]

    class _Margins(ctypes.Structure):
        _fields_ = [("cxLeftWidth", ctypes.c_int),
                    ("cxRightWidth", ctypes.c_int),
                    ("cyTopHeight", ctypes.c_int),
                    ("cyBottomHeight", ctypes.c_int)]

    # Extender el marco a toda el área cliente: requisito del backdrop.
    margins = _Margins(-1, -1, -1, -1)
    dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))

    # DWMWA_SYSTEMBACKDROP_TYPE = 38; DWMSBT_TRANSIENTWINDOW = 3
    # (Acrylic), DWMSBT_MAINWINDOW = 2 (Mica).
    for value, backend in ((3, "windows-acrylic"), (2, "windows-mica")):
        attr = ctypes.c_int(value)
        result = dwm.DwmSetWindowAttribute(
            hwnd, 38, ctypes.byref(attr), ctypes.sizeof(attr))
        if result == 0:  # S_OK
            window._archiva_native_glass = backend
            _log(f"cristal nativo aplicado: {backend}")
            return GlassResult(True, backend)
    _log("DWM rechazó el backdrop; cristal pintado")
    return GlassResult(False, "painted", "DWM sin backdrop")


def hide_title(window):
    """Conservar los controles y la zona de arrastre de la ventana nativa."""
    try:
        import objc
        view = objc.objc_object(c_void_p=int(window.winId()))
        ns = view.window()
        ns.setTitleVisibility_(1)
        ns.setTitlebarAppearsTransparent_(True)
        _try_set(ns, "setTitlebarSeparatorStyle_", 1)
    except Exception as error:
        _log(f"Barra de título del sistema: {error}")

def panel_frames(width, height, main=True, radius=24):
    if not main:
        return [(((0, 0), (width, height)), float(radius), _AUTORESIZE_W_H)]
    return [(((0, 0), (324, height)), 18., 1 << 4),
            (((330, 0), (max(1, width - 330), height)), 18., _AUTORESIZE_W_H)]


def _rounded_mask(radius):
    from AppKit import NSImage, NSBezierPath, NSColor
    edge = 2 * radius + 2
    image = NSImage.alloc().initWithSize_((edge, edge))
    image.lockFocus()
    try:
        NSColor.blackColor().setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            ((0, 0), (edge, edge)), radius, radius).fill()
    finally:
        image.unlockFocus()
    image.setCapInsets_((radius, radius, radius, radius))
    return image


def update_material(window, settings):
    """Mezcla dos materiales de macOS sin desenfocar los controles."""
    panels = getattr(window, "_archiva_panels", ())
    if not panels or settings is None:
        return
    from AppKit import NSColor
    amount = settings.glass_blur / 100
    opacity = settings.glass_opacity / 100
    for index, (blur, glass, rim) in enumerate(panels):
        if glass is not None:
            glass.setAlphaValue_(min(1., amount / .40))
            blur.setAlphaValue_(max(0., (amount - .40) / .60))
        else:
            blur.setAlphaValue_(amount)
        alpha = (0.08 + 0.90 * opacity) if index else (0.82 * opacity ** 2.2)
        rim.setFillColor_(NSColor.windowBackgroundColor().colorWithAlphaComponent_(alpha))
