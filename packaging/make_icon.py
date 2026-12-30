"""Genera el icono de Archiva dibujándolo con QPainter (sin assets).

Uso: python packaging/make_icon.py
Produce packaging/archiva.png (1024) y packaging/icon.iconset/*.png
para que build_mac.sh arme el .icns con iconutil en la Mac.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import (QColor, QGuiApplication, QImage,  # noqa: E402
                           QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)

HERE = Path(__file__).resolve().parent


def draw_icon(size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 1024.0
    p.scale(s, s)

    # Fondo redondeado oscuro cálido con resplandor.
    bg = QRectF(56, 56, 912, 912)
    grad = QLinearGradient(56, 56, 56, 968)
    grad.setColorAt(0.0, QColor("#3a2a20"))
    grad.setColorAt(1.0, QColor("#171210"))
    p.setPen(QPen(QColor(255, 255, 255, 70), 3))
    p.setBrush(grad)
    p.drawRoundedRect(bg, 210, 210)
    glow = QRadialGradient(720, 220, 560)
    glow.setColorAt(0.0, QColor(255, 138, 61, 130))
    glow.setColorAt(1.0, QColor(255, 138, 61, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(glow)
    path = QPainterPath()
    path.addRoundedRect(bg, 210, 210)
    p.save()
    p.setClipPath(path)
    p.drawRect(bg)
    p.restore()

    # Cuerpo del archivador.
    body = QRectF(212, 196, 600, 640)
    grad = QLinearGradient(body.x(), body.y(), body.x(), body.bottom())
    grad.setColorAt(0.0, QColor("#484f5a"))
    grad.setColorAt(1.0, QColor("#24272e"))
    p.setBrush(grad)
    p.setPen(QPen(QColor("#121418"), 4))
    p.drawRoundedRect(body, 64, 64)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 60), 3))
    p.drawRoundedRect(body.adjusted(4, 4, -4, -4), 60, 60)

    # Panel superior hundido.
    panel = QRectF(262, 246, 500, 170)
    grad = QLinearGradient(panel.x(), panel.y(), panel.x(), panel.bottom())
    grad.setColorAt(0.0, QColor("#2c3038"))
    grad.setColorAt(1.0, QColor("#383e48"))
    p.setBrush(grad)
    p.setPen(QPen(QColor("#16181d"), 4))
    p.drawRoundedRect(panel, 36, 36)

    # Carpetas naranjas asomando con resplandor.
    halo = QRadialGradient(512, 500, 340)
    halo.setColorAt(0.0, QColor(255, 160, 80, 170))
    halo.setColorAt(1.0, QColor(255, 140, 60, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(halo)
    p.drawEllipse(QRectF(172, 160, 680, 680))
    for i in range(4):
        folder = QRectF(292 + i * 10, 452 - i * 26, 440 - i * 20, 110)
        grad = QLinearGradient(folder.x(), folder.y(), folder.x(),
                               folder.bottom())
        grad.setColorAt(0.0, QColor("#ffc08a"))
        grad.setColorAt(1.0, QColor("#ff7d2e"))
        p.setBrush(grad)
        p.setPen(QPen(QColor(120, 50, 10, 170), 3))
        p.drawRoundedRect(folder, 14, 14)

    # Frente del cajón con portaetiqueta luminoso.
    front = QRectF(252, 540, 520, 250)
    grad = QLinearGradient(front.x(), front.y(), front.x(), front.bottom())
    grad.setColorAt(0.0, QColor("#434a55"))
    grad.setColorAt(1.0, QColor("#282c33"))
    p.setBrush(grad)
    p.setPen(QPen(QColor("#15171c"), 4))
    p.drawRoundedRect(front, 40, 40)
    p.setPen(QPen(QColor(255, 170, 100, 220), 6))
    p.drawLine(292, 544, 732, 544)
    label = QRectF(392, 612, 240, 86)
    p.setBrush(QColor("#20232a"))
    p.setPen(QPen(QColor("#101216"), 4))
    p.drawRoundedRect(label, 24, 24)
    inner = label.adjusted(18, 16, -18, -16)
    grad = QLinearGradient(inner.x(), inner.y(), inner.x(), inner.bottom())
    grad.setColorAt(0.0, QColor("#ffe3c2"))
    grad.setColorAt(1.0, QColor("#ff8a3d"))
    p.setBrush(grad)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(inner, 16, 16)
    p.end()
    return image


def main() -> int:
    app = QGuiApplication(sys.argv)  # noqa: F841 (necesaria para QPainter)
    iconset = HERE / "icon.iconset"
    iconset.mkdir(exist_ok=True)
    master = draw_icon(1024)
    master.save(str(HERE / "archiva.png"))
    # iconutil espera nombres estándar; 512@2x ya es el de 1024 px.
    for size in (16, 32, 128, 256, 512):
        draw_icon(size).save(str(iconset / f"icon_{size}x{size}.png"))
        if size <= 512:
            draw_icon(size * 2).save(
                str(iconset / f"icon_{size}x{size}@2x.png"))
    print(f"Icono generado: {HERE / 'archiva.png'} + {iconset}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
