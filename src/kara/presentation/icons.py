"""Theme-aware line icons for sidebar navigation and action buttons."""

from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap

from kara.presentation.branding import device_pixel_ratio

_IconDrawer = Callable[[QPainter, float], None]


def navigation_icon(name: str, color: str, size: int = 20) -> QPixmap:
    """Return a crisp monoline icon for one navigation section."""
    return _render_icon(_NAVIGATION_DRAWERS, name, color, size, fallback="dashboard")


def action_icon(name: str, color: str, size: int = 16) -> QPixmap:
    """Return a crisp monoline icon for toolbar and dialog actions."""
    return _render_icon(_ACTION_DRAWERS, name, color, size, fallback="more")


def section_icon(name: str, color: str, size: int = 18) -> QPixmap:
    """Return a settings-section icon from the shared navigation or action set."""
    if name in _NAVIGATION_DRAWERS:
        return navigation_icon(name, color, size)
    return action_icon(name, color, size)


def _render_icon(
    drawers: dict[str, _IconDrawer],
    name: str,
    color: str,
    size: int,
    *,
    fallback: str,
) -> QPixmap:
    ratio = device_pixel_ratio()
    pixel_size = max(1, int(size * ratio))
    pixmap = QPixmap(pixel_size, pixel_size)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(ratio)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    drawers.get(name, drawers[fallback])(painter, float(size))
    painter.end()
    return pixmap


def _draw_dashboard(painter: QPainter, size: float) -> None:
    gap = size * 0.12
    cell = (size - gap * 3) / 2
    for row in range(2):
        for column in range(2):
            painter.drawRoundedRect(
                QRectF(gap + column * (cell + gap), gap + row * (cell + gap), cell, cell),
                2.2,
                2.2,
            )


def _draw_contacts(painter: QPainter, size: float) -> None:
    painter.drawEllipse(QRectF(size * 0.34, size * 0.12, size * 0.32, size * 0.32))
    path = QPainterPath()
    path.moveTo(size * 0.18, size * 0.84)
    path.quadTo(size * 0.50, size * 0.50, size * 0.82, size * 0.84)
    painter.drawPath(path)


def _draw_notes(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.22, size * 0.12, size * 0.56, size * 0.76), 2.4, 2.4)
    painter.drawLine(QPointF(size * 0.34, size * 0.36), QPointF(size * 0.66, size * 0.36))
    painter.drawLine(QPointF(size * 0.34, size * 0.50), QPointF(size * 0.66, size * 0.50))
    painter.drawLine(QPointF(size * 0.34, size * 0.64), QPointF(size * 0.56, size * 0.64))


def _draw_reminders(painter: QPainter, size: float) -> None:
    path = QPainterPath()
    path.moveTo(size * 0.50, size * 0.16)
    path.cubicTo(size * 0.28, size * 0.16, size * 0.24, size * 0.40, size * 0.24, size * 0.52)
    path.lineTo(size * 0.18, size * 0.68)
    path.lineTo(size * 0.82, size * 0.68)
    path.lineTo(size * 0.76, size * 0.52)
    path.cubicTo(size * 0.76, size * 0.40, size * 0.72, size * 0.16, size * 0.50, size * 0.16)
    painter.drawPath(path)
    painter.drawArc(QRectF(size * 0.40, size * 0.68, size * 0.20, size * 0.16), 0, -180 * 16)


def _draw_settings(painter: QPainter, size: float) -> None:
    painter.drawEllipse(QRectF(size * 0.36, size * 0.36, size * 0.28, size * 0.28))
    painter.drawEllipse(QRectF(size * 0.18, size * 0.18, size * 0.64, size * 0.64))
    for angle in range(0, 360, 45):
        painter.save()
        painter.translate(size / 2, size / 2)
        painter.rotate(angle)
        painter.drawLine(QPointF(0, -size * 0.32), QPointF(0, -size * 0.44))
        painter.restore()


def _draw_plus(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.50, size * 0.22), QPointF(size * 0.50, size * 0.78))
    painter.drawLine(QPointF(size * 0.22, size * 0.50), QPointF(size * 0.78, size * 0.50))


def _draw_import(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.22, size * 0.18, size * 0.56, size * 0.64), 2.0, 2.0)
    painter.drawLine(QPointF(size * 0.50, size * 0.32), QPointF(size * 0.50, size * 0.62))
    painter.drawLine(QPointF(size * 0.38, size * 0.50), QPointF(size * 0.50, size * 0.64))
    painter.drawLine(QPointF(size * 0.62, size * 0.50), QPointF(size * 0.50, size * 0.64))


def _draw_export(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.22, size * 0.18, size * 0.56, size * 0.64), 2.0, 2.0)
    painter.drawLine(QPointF(size * 0.50, size * 0.64), QPointF(size * 0.50, size * 0.34))
    painter.drawLine(QPointF(size * 0.38, size * 0.46), QPointF(size * 0.50, size * 0.32))
    painter.drawLine(QPointF(size * 0.62, size * 0.46), QPointF(size * 0.50, size * 0.32))


def _draw_view(painter: QPainter, size: float) -> None:
    path = QPainterPath()
    path.moveTo(size * 0.12, size * 0.50)
    path.quadTo(size * 0.50, size * 0.18, size * 0.88, size * 0.50)
    path.quadTo(size * 0.50, size * 0.82, size * 0.12, size * 0.50)
    painter.drawPath(path)
    painter.drawEllipse(QRectF(size * 0.40, size * 0.40, size * 0.20, size * 0.20))


def _draw_edit(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.28, size * 0.72), QPointF(size * 0.68, size * 0.32))
    painter.drawLine(QPointF(size * 0.62, size * 0.26), QPointF(size * 0.74, size * 0.38))
    painter.drawLine(QPointF(size * 0.22, size * 0.78), QPointF(size * 0.34, size * 0.72))
    painter.drawLine(QPointF(size * 0.22, size * 0.78), QPointF(size * 0.28, size * 0.66))


def _draw_star(painter: QPainter, size: float) -> None:
    path = QPainterPath()
    path.moveTo(size * 0.50, size * 0.14)
    path.lineTo(size * 0.61, size * 0.40)
    path.lineTo(size * 0.88, size * 0.40)
    path.lineTo(size * 0.66, size * 0.56)
    path.lineTo(size * 0.74, size * 0.84)
    path.lineTo(size * 0.50, size * 0.68)
    path.lineTo(size * 0.26, size * 0.84)
    path.lineTo(size * 0.34, size * 0.56)
    path.lineTo(size * 0.12, size * 0.40)
    path.lineTo(size * 0.39, size * 0.40)
    path.closeSubpath()
    painter.drawPath(path)


def _draw_trash(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.22, size * 0.30), QPointF(size * 0.78, size * 0.30))
    painter.drawLine(QPointF(size * 0.40, size * 0.30), QPointF(size * 0.42, size * 0.20))
    painter.drawLine(QPointF(size * 0.60, size * 0.30), QPointF(size * 0.58, size * 0.20))
    painter.drawRoundedRect(QRectF(size * 0.28, size * 0.30, size * 0.44, size * 0.52), 1.8, 1.8)
    painter.drawLine(QPointF(size * 0.42, size * 0.42), QPointF(size * 0.42, size * 0.70))
    painter.drawLine(QPointF(size * 0.58, size * 0.42), QPointF(size * 0.58, size * 0.70))


def _draw_folder_plus(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.16, size * 0.34, size * 0.68, size * 0.46), 2.0, 2.0)
    painter.drawLine(QPointF(size * 0.16, size * 0.34), QPointF(size * 0.34, size * 0.22))
    painter.drawLine(QPointF(size * 0.34, size * 0.22), QPointF(size * 0.52, size * 0.34))
    painter.drawLine(QPointF(size * 0.50, size * 0.46), QPointF(size * 0.50, size * 0.68))
    painter.drawLine(QPointF(size * 0.39, size * 0.57), QPointF(size * 0.61, size * 0.57))


def _draw_folder_edit(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.16, size * 0.34, size * 0.68, size * 0.46), 2.0, 2.0)
    painter.drawLine(QPointF(size * 0.16, size * 0.34), QPointF(size * 0.34, size * 0.22))
    painter.drawLine(QPointF(size * 0.34, size * 0.22), QPointF(size * 0.52, size * 0.34))
    painter.drawLine(QPointF(size * 0.40, size * 0.66), QPointF(size * 0.64, size * 0.42))


def _draw_folder(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.16, size * 0.34, size * 0.68, size * 0.46), 2.0, 2.0)
    painter.drawLine(QPointF(size * 0.16, size * 0.34), QPointF(size * 0.34, size * 0.22))
    painter.drawLine(QPointF(size * 0.34, size * 0.22), QPointF(size * 0.52, size * 0.34))


def _draw_more(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.28, size * 0.40), QPointF(size * 0.50, size * 0.62))
    painter.drawLine(QPointF(size * 0.50, size * 0.62), QPointF(size * 0.72, size * 0.40))


def _draw_less(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.28, size * 0.60), QPointF(size * 0.50, size * 0.38))
    painter.drawLine(QPointF(size * 0.50, size * 0.38), QPointF(size * 0.72, size * 0.60))


def _draw_prev(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.60, size * 0.26), QPointF(size * 0.38, size * 0.50))
    painter.drawLine(QPointF(size * 0.38, size * 0.50), QPointF(size * 0.60, size * 0.74))


def _draw_next(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.40, size * 0.26), QPointF(size * 0.62, size * 0.50))
    painter.drawLine(QPointF(size * 0.62, size * 0.50), QPointF(size * 0.40, size * 0.74))


def _draw_copy(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.34, size * 0.18, size * 0.46, size * 0.52), 1.8, 1.8)
    painter.drawRoundedRect(QRectF(size * 0.20, size * 0.32, size * 0.46, size * 0.52), 1.8, 1.8)


def _draw_pin(painter: QPainter, size: float) -> None:
    painter.drawEllipse(QRectF(size * 0.34, size * 0.16, size * 0.32, size * 0.32))
    painter.drawLine(QPointF(size * 0.50, size * 0.48), QPointF(size * 0.50, size * 0.84))


def _draw_archive(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.18, size * 0.34, size * 0.64, size * 0.46), 2.0, 2.0)
    painter.drawRoundedRect(QRectF(size * 0.16, size * 0.20, size * 0.68, size * 0.16), 1.6, 1.6)
    painter.drawLine(QPointF(size * 0.38, size * 0.54), QPointF(size * 0.62, size * 0.54))


def _draw_restore(painter: QPainter, size: float) -> None:
    painter.drawArc(QRectF(size * 0.22, size * 0.22, size * 0.56, size * 0.56), 40 * 16, 260 * 16)
    painter.drawLine(QPointF(size * 0.28, size * 0.28), QPointF(size * 0.28, size * 0.46))
    painter.drawLine(QPointF(size * 0.28, size * 0.28), QPointF(size * 0.46, size * 0.28))


def _draw_template(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.22, size * 0.14, size * 0.56, size * 0.72), 2.2, 2.2)
    painter.drawLine(QPointF(size * 0.34, size * 0.34), QPointF(size * 0.66, size * 0.34))
    painter.drawLine(QPointF(size * 0.34, size * 0.48), QPointF(size * 0.66, size * 0.48))
    painter.drawLine(QPointF(size * 0.34, size * 0.62), QPointF(size * 0.54, size * 0.62))


def _draw_bold(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.34, size * 0.20), QPointF(size * 0.34, size * 0.80))
    painter.drawArc(QRectF(size * 0.34, size * 0.20, size * 0.34, size * 0.28), -90 * 16, 180 * 16)
    painter.drawArc(QRectF(size * 0.34, size * 0.48, size * 0.38, size * 0.32), -90 * 16, 180 * 16)


def _draw_italic(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.58, size * 0.20), QPointF(size * 0.42, size * 0.80))
    painter.drawLine(QPointF(size * 0.40, size * 0.20), QPointF(size * 0.68, size * 0.20))
    painter.drawLine(QPointF(size * 0.32, size * 0.80), QPointF(size * 0.60, size * 0.80))


def _draw_underline(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.32, size * 0.20), QPointF(size * 0.32, size * 0.58))
    painter.drawLine(QPointF(size * 0.68, size * 0.20), QPointF(size * 0.68, size * 0.58))
    painter.drawArc(QRectF(size * 0.32, size * 0.42, size * 0.36, size * 0.28), 0, -180 * 16)
    painter.drawLine(QPointF(size * 0.26, size * 0.82), QPointF(size * 0.74, size * 0.82))


def _draw_list(painter: QPainter, size: float) -> None:
    painter.drawEllipse(QRectF(size * 0.18, size * 0.24, size * 0.10, size * 0.10))
    painter.drawEllipse(QRectF(size * 0.18, size * 0.46, size * 0.10, size * 0.10))
    painter.drawEllipse(QRectF(size * 0.18, size * 0.68, size * 0.10, size * 0.10))
    painter.drawLine(QPointF(size * 0.38, size * 0.29), QPointF(size * 0.82, size * 0.29))
    painter.drawLine(QPointF(size * 0.38, size * 0.51), QPointF(size * 0.82, size * 0.51))
    painter.drawLine(QPointF(size * 0.38, size * 0.73), QPointF(size * 0.82, size * 0.73))


def _draw_numbered(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.20, size * 0.22), QPointF(size * 0.28, size * 0.22))
    painter.drawLine(QPointF(size * 0.28, size * 0.22), QPointF(size * 0.28, size * 0.36))
    painter.drawLine(QPointF(size * 0.20, size * 0.50), QPointF(size * 0.30, size * 0.50))
    painter.drawLine(QPointF(size * 0.20, size * 0.74), QPointF(size * 0.30, size * 0.74))
    painter.drawLine(QPointF(size * 0.42, size * 0.29), QPointF(size * 0.82, size * 0.29))
    painter.drawLine(QPointF(size * 0.42, size * 0.51), QPointF(size * 0.82, size * 0.51))
    painter.drawLine(QPointF(size * 0.42, size * 0.73), QPointF(size * 0.82, size * 0.73))


def _draw_align_right(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.22, size * 0.28), QPointF(size * 0.78, size * 0.28))
    painter.drawLine(QPointF(size * 0.38, size * 0.50), QPointF(size * 0.78, size * 0.50))
    painter.drawLine(QPointF(size * 0.30, size * 0.72), QPointF(size * 0.78, size * 0.72))


def _draw_align_center(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.22, size * 0.28), QPointF(size * 0.78, size * 0.28))
    painter.drawLine(QPointF(size * 0.32, size * 0.50), QPointF(size * 0.68, size * 0.50))
    painter.drawLine(QPointF(size * 0.26, size * 0.72), QPointF(size * 0.74, size * 0.72))


def _draw_align_left(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.22, size * 0.28), QPointF(size * 0.78, size * 0.28))
    painter.drawLine(QPointF(size * 0.22, size * 0.50), QPointF(size * 0.62, size * 0.50))
    painter.drawLine(QPointF(size * 0.22, size * 0.72), QPointF(size * 0.70, size * 0.72))


def _draw_link(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.16, size * 0.38, size * 0.38, size * 0.24), 6.0, 6.0)
    painter.drawRoundedRect(QRectF(size * 0.46, size * 0.38, size * 0.38, size * 0.24), 6.0, 6.0)


def _draw_palette(painter: QPainter, size: float) -> None:
    painter.drawEllipse(QRectF(size * 0.18, size * 0.18, size * 0.64, size * 0.64))
    painter.drawEllipse(QRectF(size * 0.34, size * 0.32, size * 0.10, size * 0.10))
    painter.drawEllipse(QRectF(size * 0.54, size * 0.32, size * 0.10, size * 0.10))
    painter.drawEllipse(QRectF(size * 0.44, size * 0.52, size * 0.10, size * 0.10))


def _draw_check(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.22, size * 0.52), QPointF(size * 0.42, size * 0.72))
    painter.drawLine(QPointF(size * 0.42, size * 0.72), QPointF(size * 0.78, size * 0.30))


def _draw_snooze(painter: QPainter, size: float) -> None:
    painter.drawEllipse(QRectF(size * 0.18, size * 0.22, size * 0.56, size * 0.56))
    painter.drawLine(QPointF(size * 0.46, size * 0.36), QPointF(size * 0.46, size * 0.52))
    painter.drawLine(QPointF(size * 0.46, size * 0.52), QPointF(size * 0.58, size * 0.60))
    painter.drawLine(QPointF(size * 0.70, size * 0.22), QPointF(size * 0.84, size * 0.22))
    painter.drawLine(QPointF(size * 0.77, size * 0.16), QPointF(size * 0.77, size * 0.28))


def _draw_logout(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.16, size * 0.18, size * 0.42, size * 0.64), 2.0, 2.0)
    painter.drawLine(QPointF(size * 0.40, size * 0.50), QPointF(size * 0.84, size * 0.50))
    painter.drawLine(QPointF(size * 0.68, size * 0.34), QPointF(size * 0.84, size * 0.50))
    painter.drawLine(QPointF(size * 0.68, size * 0.66), QPointF(size * 0.84, size * 0.50))


def _draw_lock(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.24, size * 0.46, size * 0.52, size * 0.36), 2.0, 2.0)
    painter.drawArc(QRectF(size * 0.34, size * 0.16, size * 0.32, size * 0.36), 0, 180 * 16)
    painter.drawEllipse(QRectF(size * 0.46, size * 0.58, size * 0.08, size * 0.08))


def _draw_unlock(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.24, size * 0.46, size * 0.52, size * 0.36), 2.0, 2.0)
    painter.drawArc(QRectF(size * 0.42, size * 0.16, size * 0.32, size * 0.36), 20 * 16, 160 * 16)
    painter.drawEllipse(QRectF(size * 0.46, size * 0.58, size * 0.08, size * 0.08))


def _draw_backup(painter: QPainter, size: float) -> None:
    painter.drawEllipse(QRectF(size * 0.22, size * 0.16, size * 0.56, size * 0.18))
    painter.drawLine(QPointF(size * 0.22, size * 0.25), QPointF(size * 0.22, size * 0.74))
    painter.drawLine(QPointF(size * 0.78, size * 0.25), QPointF(size * 0.78, size * 0.74))
    painter.drawArc(QRectF(size * 0.22, size * 0.64, size * 0.56, size * 0.18), 0, -180 * 16)
    painter.drawArc(QRectF(size * 0.22, size * 0.40, size * 0.56, size * 0.18), 0, -180 * 16)


def _draw_user(painter: QPainter, size: float) -> None:
    painter.drawEllipse(QRectF(size * 0.34, size * 0.14, size * 0.32, size * 0.32))
    path = QPainterPath()
    path.moveTo(size * 0.18, size * 0.84)
    path.quadTo(size * 0.50, size * 0.50, size * 0.82, size * 0.84)
    painter.drawPath(path)


def _draw_clock(painter: QPainter, size: float) -> None:
    painter.drawEllipse(QRectF(size * 0.16, size * 0.16, size * 0.68, size * 0.68))
    painter.drawLine(QPointF(size * 0.50, size * 0.50), QPointF(size * 0.50, size * 0.30))
    painter.drawLine(QPointF(size * 0.50, size * 0.50), QPointF(size * 0.66, size * 0.58))


def _draw_bell(painter: QPainter, size: float) -> None:
    path = QPainterPath()
    path.moveTo(size * 0.50, size * 0.16)
    path.cubicTo(size * 0.28, size * 0.16, size * 0.24, size * 0.40, size * 0.24, size * 0.52)
    path.lineTo(size * 0.18, size * 0.68)
    path.lineTo(size * 0.82, size * 0.68)
    path.lineTo(size * 0.76, size * 0.52)
    path.cubicTo(size * 0.76, size * 0.40, size * 0.72, size * 0.16, size * 0.50, size * 0.16)
    painter.drawPath(path)
    painter.drawArc(QRectF(size * 0.40, size * 0.68, size * 0.20, size * 0.16), 0, -180 * 16)


def _draw_keyboard(painter: QPainter, size: float) -> None:
    painter.drawRoundedRect(QRectF(size * 0.12, size * 0.28, size * 0.76, size * 0.46), 2.0, 2.0)
    painter.drawLine(QPointF(size * 0.28, size * 0.50), QPointF(size * 0.72, size * 0.50))


def _draw_info(painter: QPainter, size: float) -> None:
    painter.drawEllipse(QRectF(size * 0.18, size * 0.18, size * 0.64, size * 0.64))
    painter.drawLine(QPointF(size * 0.50, size * 0.44), QPointF(size * 0.50, size * 0.68))
    painter.drawPoint(QPointF(size * 0.50, size * 0.32))


def _draw_spark(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.50, size * 0.12), QPointF(size * 0.50, size * 0.88))
    painter.drawLine(QPointF(size * 0.12, size * 0.50), QPointF(size * 0.88, size * 0.50))
    painter.drawLine(QPointF(size * 0.26, size * 0.26), QPointF(size * 0.74, size * 0.74))
    painter.drawLine(QPointF(size * 0.74, size * 0.26), QPointF(size * 0.26, size * 0.74))


def _draw_send(painter: QPainter, size: float) -> None:
    path = QPainterPath()
    path.moveTo(size * 0.16, size * 0.70)
    path.lineTo(size * 0.86, size * 0.20)
    path.lineTo(size * 0.40, size * 0.86)
    path.lineTo(size * 0.38, size * 0.56)
    path.closeSubpath()
    painter.drawPath(path)
    painter.drawLine(QPointF(size * 0.38, size * 0.56), QPointF(size * 0.62, size * 0.40))


def _draw_sliders(painter: QPainter, size: float) -> None:
    painter.drawLine(QPointF(size * 0.22, size * 0.30), QPointF(size * 0.78, size * 0.30))
    painter.drawLine(QPointF(size * 0.22, size * 0.50), QPointF(size * 0.78, size * 0.50))
    painter.drawLine(QPointF(size * 0.22, size * 0.70), QPointF(size * 0.78, size * 0.70))
    painter.drawEllipse(QRectF(size * 0.34, size * 0.24, size * 0.12, size * 0.12))
    painter.drawEllipse(QRectF(size * 0.54, size * 0.44, size * 0.12, size * 0.12))
    painter.drawEllipse(QRectF(size * 0.40, size * 0.64, size * 0.12, size * 0.12))


_NAVIGATION_DRAWERS: dict[str, _IconDrawer] = {
    "dashboard": _draw_dashboard,
    "contacts": _draw_contacts,
    "notes": _draw_notes,
    "reminders": _draw_reminders,
    "assistant": _draw_spark,
    "settings": _draw_settings,
}

_ACTION_DRAWERS: dict[str, _IconDrawer] = {
    "plus": _draw_plus,
    "import": _draw_import,
    "export": _draw_export,
    "view": _draw_view,
    "edit": _draw_edit,
    "star": _draw_star,
    "trash": _draw_trash,
    "folder": _draw_folder,
    "folder_plus": _draw_folder_plus,
    "folder_edit": _draw_folder_edit,
    "more": _draw_more,
    "less": _draw_less,
    "prev": _draw_prev,
    "next": _draw_next,
    "copy": _draw_copy,
    "pin": _draw_pin,
    "archive": _draw_archive,
    "restore": _draw_restore,
    "template": _draw_template,
    "bold": _draw_bold,
    "italic": _draw_italic,
    "underline": _draw_underline,
    "list": _draw_list,
    "numbered": _draw_numbered,
    "align_right": _draw_align_right,
    "align_center": _draw_align_center,
    "align_left": _draw_align_left,
    "link": _draw_link,
    "palette": _draw_palette,
    "check": _draw_check,
    "snooze": _draw_snooze,
    "logout": _draw_logout,
    "lock": _draw_lock,
    "unlock": _draw_unlock,
    "backup": _draw_backup,
    "user": _draw_user,
    "clock": _draw_clock,
    "bell": _draw_bell,
    "keyboard": _draw_keyboard,
    "info": _draw_info,
    "spark": _draw_spark,
    "send": _draw_send,
    "sliders": _draw_sliders,
}
