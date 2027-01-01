"""Aspecto de la ventana: colores, hoja de estilos e iconos.

Todo el diseño vive aquí para que gui.py solo se ocupe del comportamiento.
Los iconos son trazos SVG propios (sin archivos ni paquetes extra) que se
pintan del color del tema.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

FONTS = ("Segoe UI Variable Text", "Segoe UI", "SF Pro Text", "Inter", "Noto Sans", "DejaVu Sans")


@dataclass(frozen=True)
class Palette:
    bg: str  # fondo de la zona principal
    side: str  # barra lateral
    card: str
    raised: str  # botones, pestañas y campos sobre una tarjeta
    hover: str
    line: str
    ink: str
    soft: str  # texto secundario
    accent: str
    accent_hover: str
    on_accent: str  # texto sobre el acento
    accent_soft: str  # fondo suave del acento (píldoras, brillo)
    good: str
    warn: str
    bad: str
    blue: str
    purple: str
    shade: str  # velo detrás de una confirmación


DARK = Palette(
    bg="#0d0f12", side="#0f1115", card="#15181d", raised="#1c2027", hover="#252a32", line="#22262d",
    ink="#eceef1", soft="#98a1ac", accent="#3ddc97", accent_hover="#5fe6ab", on_accent="#07140e",
    accent_soft="#143024", good="#3ddc97", warn="#f5c451", bad="#ff8a65", blue="#6b9bff", purple="#b18cff",
    shade="rgba(5, 6, 8, 190)",
)
LIGHT = Palette(
    bg="#f4f5f7", side="#eceef1", card="#ffffff", raised="#eef0f3", hover="#e2e5ea", line="#e3e6ea",
    ink="#15181d", soft="#5d6470", accent="#0e9f6e", accent_hover="#0b8a5f", on_accent="#ffffff",
    accent_soft="#dcf5ea", good="#0e9f6e", warn="#b7791f", bad="#d14b2c", blue="#2f6fea", purple="#7b4fd6",
    shade="rgba(20, 24, 30, 120)",
)


def stylesheet(p: Palette) -> str:
    """Hoja de estilos de toda la ventana. Los controles se eligen por su objectName o su propiedad `kind`."""
    return f"""
    * {{ font-size: 13px; color: {p.ink}; outline: none; }}
    #root, #pages, #pages > QWidget {{ background: {p.bg}; }}
    #sidebar {{ background: {p.side}; border-right: 1px solid {p.line}; }}
    QLabel {{ background: transparent; }}
    QLabel[kind="brand"] {{ font-size: 15px; font-weight: 700; }}
    QLabel[kind="title"] {{ font-size: 24px; font-weight: 700; }}
    QLabel[kind="heading"] {{ font-size: 16px; font-weight: 700; }}
    QLabel[kind="big"] {{ font-size: 22px; font-weight: 700; }}
    QLabel[kind="strong"] {{ font-size: 14px; font-weight: 600; }}
    QLabel[kind="soft"] {{ color: {p.soft}; }}
    QLabel[kind="small"] {{ color: {p.soft}; font-size: 12px; }}
    QLabel[kind="good"] {{ color: {p.good}; font-size: 12px; font-weight: 600; }}
    QLabel[kind="warning"] {{ color: {p.warn}; font-size: 12px; font-weight: 600; }}
    QLabel[kind="problem"] {{ color: {p.bad}; font-size: 12px; font-weight: 600; }}
    QLabel[kind="pill"] {{
        background: {p.accent_soft}; color: {p.accent}; border-radius: 11px; padding: 3px 10px;
        font-size: 12px; font-weight: 600;
    }}
    QLabel[kind="pill-warning"] {{
        background: {p.raised}; color: {p.warn}; border-radius: 11px; padding: 3px 10px;
        font-size: 12px; font-weight: 600;
    }}
    QFrame[kind="card"] {{ background: {p.card}; border: 1px solid {p.line}; border-radius: 16px; }}
    QFrame[kind="hero"] {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {p.accent_soft}, stop:0.65 {p.card});
        border: 1px solid {p.line}; border-radius: 18px;
    }}
    QFrame[kind="phone"] {{ background: {p.card}; border: 1px solid {p.line}; border-radius: 12px; }}
    QFrame[kind="bar"] {{ background: {p.card}; border-top: 1px solid {p.line}; }}
    QFrame[kind="line"] {{ background: {p.line}; border: none; max-height: 1px; min-height: 1px; }}
    QFrame[kind="segmented"] {{ background: {p.raised}; border-radius: 10px; }}
    QPushButton {{
        background: {p.raised}; border: 1px solid {p.line}; border-radius: 10px;
        padding: 0 16px; min-height: 38px; font-weight: 600;
    }}
    QPushButton:hover {{ background: {p.hover}; }}
    QPushButton:disabled {{ color: {p.soft}; }}
    QPushButton[kind="primary"] {{
        background: {p.accent}; color: {p.on_accent}; border: none; border-radius: 12px;
        min-height: 44px; padding: 0 22px; font-size: 14px; font-weight: 700;
    }}
    QPushButton[kind="primary"]:hover {{ background: {p.accent_hover}; }}
    QPushButton[kind="primary"]:disabled {{ background: {p.raised}; color: {p.soft}; }}
    QPushButton[kind="nav"] {{
        background: transparent; border: none; border-radius: 10px; text-align: left;
        padding: 0 12px; min-height: 44px; color: {p.soft}; font-size: 14px; font-weight: 500;
    }}
    QPushButton[kind="nav"]:hover {{ background: {p.raised}; color: {p.ink}; }}
    QPushButton[kind="nav"]:checked {{ background: {p.raised}; color: {p.ink}; font-weight: 700; }}
    QPushButton[kind="segment"] {{
        background: transparent; border: none; border-radius: 8px; min-height: 30px; padding: 0 12px;
        color: {p.soft}; font-size: 12px; font-weight: 500;
    }}
    QPushButton[kind="segment"]:hover {{ color: {p.ink}; }}
    QPushButton[kind="segment"]:checked {{ background: {p.hover}; color: {p.ink}; font-weight: 700; }}
    QComboBox {{
        background: {p.raised}; border: 1px solid {p.line}; border-radius: 10px; padding: 0 10px; min-height: 32px;
    }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{
        background: {p.card}; border: 1px solid {p.line}; selection-background-color: {p.hover};
        selection-color: {p.ink}; padding: 4px;
    }}
    QFrame[kind="row"] {{ background: transparent; border: none; border-top: 1px solid {p.line}; }}
    QFrame[kind="row"]:hover {{ background: {p.raised}; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {p.hover}; border-radius: 4px; min-height: 32px; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
        background: none; height: 0;
    }}
    QTextEdit {{
        background: {p.card}; border: 1px solid {p.line}; border-radius: 14px; padding: 10px;
        selection-background-color: {p.accent_soft};
    }}
    #shade {{ background: {p.shade}; }}
    QFrame[kind="sheet"] {{ background: {p.card}; border: 1px solid {p.line}; border-radius: 22px; }}
    QToolTip {{ background: {p.card}; color: {p.ink}; border: 1px solid {p.line}; padding: 6px; }}
    """


# Trazos de 24 × 24, estilo lineal. {c} es el color.
ICONS = {
    "home": '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
    "optimize": '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/>'
    '<path d="M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/>',
    "monitor": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    "undo": '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/>',
    "scan": '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
    "pause": '<path d="M9 5v14M15 5v14"/>',
    "play": '<path d="M7 5l12 7-12 7z"/>',
    "usb": '<rect x="7" y="2" width="10" height="20" rx="2.5"/><path d="M11 18h2"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
}


def icon(name: str, color: str, size: int = 18) -> QIcon:
    return QIcon(pixmap(name, color, size))


def pixmap(name: str, color: str, size: int = 18, width: float = 2.0) -> QPixmap:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>'
    )
    ratio = 2  # nítido también en pantallas con escala
    image = QPixmap(size * ratio, size * ratio)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size * ratio, size * ratio))
    painter.end()
    image.setDevicePixelRatio(ratio)
    return image


def mix(color: str, alpha: int) -> QColor:
    """El mismo color con transparencia, para rellenos suaves."""
    result = QColor(color)
    result.setAlpha(alpha)
    return result
