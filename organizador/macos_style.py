"""Surfaces and controls shared by the project window and the sheets."""
from PySide6.QtGui import QFontDatabase

SYSTEM = QFontDatabase.SystemFont.GeneralFont


def stylesheet(light, contrast=False):
    text, secondary, surface, well, line, button, hover, stripe, selected = (
        ("#1d1d1f", "#595962", "#ffffff", "#f2f2f5", "#d8d8dd", "#ffffff",
         "#e9e9ee", "#f7f7f9", "#dcecff") if light else
        ("#f5f5f7", "#c3c3ca", "#1c1c1e", "#2c2c2e", "#444447", "#39393c",
         "#505054", "#242426", "#164977"))
    if contrast:
        line = secondary
    font = QFontDatabase.systemFont(SYSTEM).family()
    return f"""
    QWidget {{color:{text}; background:transparent; font-family:"{font}"; font-size:13px;}}
    QDialog, QMessageBox, QMenu, QToolTip {{background:{surface}; color:{text};}}
    QMenu {{padding:5px; border:1px solid {line}; border-radius:9px;}}
    QMenu::item {{padding:6px 18px; border-radius:5px;}}
    QMenu::item:selected {{background:#0066cc; color:white;}}
    QLabel#titulo {{font-family:Montserrat; font-weight:800; font-size:21px;letter-spacing:1px;}}
    QLabel#subtitulo, QLabel#estado, QLabel#cfg_nota, QLabel#fin_aviso {{color:{secondary};font-size:12px;}}
    QLabel#workspaceTitle, QLabel#cfg_titulo, QLabel#fin_titulo {{font-size:23px;font-weight:700;}}
    QLabel#etiqueta, QLabel#cfg_seccion, QLabel#fin_etiqueta {{font-size:12px;font-weight:600;color:{secondary};}}
    QLabel#empty {{color:{secondary};font-size:14px;}}
    QLabel#chip {{color:{secondary};font-size:12px;font-weight:500;}}
    QPushButton {{border:1px solid {line};background:{button};border-radius:8px;padding:5px 12px;font-size:13px;font-weight:500;}}
    QPushButton:hover {{background:{hover};}}
    QPushButton:pressed, QPushButton:checked {{background:{selected};}}
    QPushButton:disabled, QCheckBox:disabled {{color:{secondary};background:transparent;}}
    QPushButton#cta, QPushButton#fin_continuar, QPushButton#cfg_principal {{background:#0069d9;color:white;border:none;font-weight:600;}}
    QPushButton#cta:hover, QPushButton#fin_continuar:hover, QPushButton#cfg_principal:hover {{background:#0054b8;}}
    QPushButton#cta:disabled {{background:{well};color:{secondary};border:1px solid {line};}}
    QPushButton#segment {{border:none;background:transparent;padding:2px;color:{secondary};}}
    QPushButton#segment:checked {{color:{text};font-weight:600;}}
    QPushButton#repair {{color:{"#005dbd" if light else "#78bcff"};font-weight:600;}}
    QCheckBox::indicator, QRadioButton::indicator {{width:14px;height:14px;background:{button};border:1px solid {secondary};border-radius:4px;}}
    QRadioButton::indicator {{border-radius:8px;}}
    QCheckBox::indicator:checked, QRadioButton::indicator:checked {{background:#007aff;border:2px solid {button};}}
    QScrollBar:vertical {{background:transparent;width:8px;}}
    QScrollBar::handle:vertical {{background:{line};min-height:26px;border-radius:4px;}}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{height:0;}}
    QCheckBox, QRadioButton {{spacing:7px;}}
    QLineEdit, QListWidget {{background:{button};border:1px solid {line};border-radius:8px;padding:4px 9px;selection-background-color:#0069d9;selection-color:white;}}
    QLineEdit#finder {{background:{well};}}
    QListWidget::item {{padding:4px;border-radius:5px;}}
    QListWidget::item:selected {{background:{selected};color:{text};}}
    QScrollArea {{border:none;}}
    QTableWidget {{border:none;background:{surface};alternate-background-color:{stripe};selection-background-color:{selected};selection-color:{text};}}
    QTableWidget::item {{padding:4px 6px;}}
    QTableWidget::item:hover {{background:{hover};}}
    QHeaderView::section {{padding:7px 6px;background:{surface};border:0;border-bottom:1px solid {line};color:{secondary};font-weight:600;font-size:12px;}}
    QProgressBar {{background:{line};border:none;border-radius:3px;}}
    QProgressBar::chunk {{background:#007aff;border-radius:3px;}}
    QLineEdit:focus, QPushButton:focus, QListWidget:focus, QCheckBox:focus, QFrame#panel:focus {{border:2px solid #409cff;}}
    """


def glass(light):
    fill = "rgba(255,255,255,125)" if light else "rgba(255,255,255,26)"
    edge = "rgba(255,255,255,195)" if light else "rgba(255,255,255,60)"
    field = "rgba(60,65,75,22)" if light else "rgba(0,0,0,60)"
    table = "rgba(255,255,255,137)" if light else "rgba(25,25,28,137)"
    return f"""
    QListWidget, QLineEdit#finder {{background:{field}; border:1px solid {edge};border-radius:14px;}}
    QPushButton:enabled {{border:1px solid {edge};background:{fill};border-radius:15px;}}
    QPushButton:enabled:hover {{background:rgba(100,160,240,72);}}
    QPushButton:enabled:pressed, QPushButton:enabled:checked {{background:rgba(65,143,252,100);}}
    QPushButton#segment:enabled {{border:none;background:transparent;}}
    QPushButton#cta:enabled {{background:#0069d9;border:1px solid {edge};border-radius:18px;}}
    QPushButton#cta:enabled:hover {{background:#0054b8;}}
    QTableWidget {{background:{table}; border:1px solid {edge};border-radius:16px;padding:5px;}}
    QHeaderView::section {{background:transparent;}}
    QLineEdit#finder:focus, QPushButton:enabled:focus, QListWidget:focus {{border:2px solid #409cff;}}
    """
