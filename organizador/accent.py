"""Selector HSV con entrada RGB hexadecimal exacta."""
import math
import re
from PySide6.QtCore import Qt, QPointF, Signal
from PySide6.QtGui import QColor, QConicalGradient, QRadialGradient, QPainter, QPen
from PySide6.QtWidgets import (QWidget, QLabel, QHBoxLayout, QVBoxLayout,
                               QLineEdit, QSlider, QPushButton)

DEFAULT = "#ff8a3d"


class Wheel(QWidget):
    picked = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.setFixedSize(144, 144)
        self.setAccessibleName("Rueda de tono y saturación")
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.h, self.s, self.v = 0., 1., 1.

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(72, 72)
        hue = QConicalGradient(center, 0)
        for i in range(7):
            hue.setColorAt(i / 6, QColor.fromHsv((60*i) % 360, 255, 255))
        fade = QRadialGradient(center, 65)
        fade.setColorAt(0, QColor("white"))
        fade.setColorAt(1, QColor(255,255,255,0))
        p.setPen(Qt.PenStyle.NoPen)
        for brush in (hue, fade, QColor(0,0,0,round(255*(1-self.v)))):
            p.setBrush(brush)
            p.drawEllipse(center, 65, 65)
        angle = self.h * math.tau
        pos = center + QPointF(math.cos(angle), -math.sin(angle)) * (65*self.s)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for color, width in (("#222222",4), ("white",2)):
            p.setPen(QPen(QColor(color), width))
            p.drawEllipse(pos, 5, 5)
        p.end()

    def mousePressEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            x, y = event.position().x()-72, 72-event.position().y()
            self.picked.emit(math.atan2(y,x)/math.tau % 1, min(1.,math.hypot(x,y)/65))

    mouseMoveEvent = mousePressEvent


class AccentPicker(QWidget):
    changed = Signal(str)

    def __init__(self, value):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.wheel = Wheel()
        layout.addWidget(self.wheel)
        right = QVBoxLayout()
        layout.addLayout(right, 1)
        row = QHBoxLayout()
        self.sample = QLabel()
        self.sample.setFixedSize(28,28)
        row.addWidget(self.sample)
        row.addWidget(QLabel("HEX"))
        self.code = QLineEdit()
        self.code.setMaxLength(7)
        self.code.setFixedWidth(103)
        self.code.setAccessibleName("Código de color hexadecimal")
        row.addWidget(self.code)
        reset = QPushButton("Original")
        reset.clicked.connect(lambda: self.set_color(DEFAULT))
        row.addWidget(reset)
        row.addStretch()
        right.addLayout(row)
        self.level = QSlider(Qt.Orientation.Horizontal)
        self.level.setRange(0,255)
        self.level.setAccessibleName("Brillo del color")
        right.addWidget(QLabel("Brillo"))
        right.addWidget(self.level)
        presets = QHBoxLayout()
        for name, color in (("Naranja", DEFAULT), ("Verde","#34c759"), ("Azul","#007aff"),
                            ("Amarillo","#ffcc00"), ("Morado","#af52de"), ("Rosa","#ff2d55")):
            button = QPushButton()
            button.setToolTip(name)
            button.setAccessibleName(name)
            button.setFixedSize(22,22)
            button.setStyleSheet(f"QPushButton:enabled {{background:{color};border-radius:11px;padding:0;border:1px solid #888888;}}")
            button.clicked.connect(lambda _, c=color: self.set_color(c))
            presets.addWidget(button)
        presets.addStretch()
        right.addLayout(presets)
        self.wheel.picked.connect(self.pick)
        self.level.valueChanged.connect(self.brightness)
        self.code.editingFinished.connect(self.from_hex)
        self.set_color(value, False)

    def from_hex(self):
        code = self.code.text().strip().lstrip("#")
        if re.fullmatch("[0-9A-Fa-f]{6}", code):
            self.set_color("#"+code)
        else:
            self.code.setText(self.current.upper())

    def set_color(self, value, notify=True):
        color = QColor(value)
        w = self.wheel
        w.h, w.s, w.v = max(0.,color.hsvHueF()), color.hsvSaturationF(), color.valueF()
        self.level.blockSignals(True)
        self.level.setValue(color.value())
        self.level.blockSignals(False)
        self.display(color, notify)

    def brightness(self, value):
        self.wheel.v = value / 255
        self.pick(self.wheel.h,self.wheel.s)

    def pick(self, h, s):
        self.wheel.h, self.wheel.s = h, s
        self.display(QColor.fromHsvF(h,s,self.wheel.v), True)

    def display(self, color, notify):
        self.current = color.name()
        self.wheel.update()
        self.code.setText(self.current.upper())
        self.sample.setStyleSheet(f"background:{self.current};border:1px solid #999999;border-radius:8px;")
        if notify:
            self.changed.emit(self.current)
