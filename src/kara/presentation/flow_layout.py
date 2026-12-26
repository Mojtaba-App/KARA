"""Wrapping flow layout that keeps RTL action rows usable on narrow windows."""

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QLayoutItem, QSizePolicy, QWidget


class FlowLayout(QLayout):
    """Place child widgets in wrapping rows, starting from the physical right in RTL."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        margin: int = 0,
        spacing: int = 8,
    ) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self.setContentsMargins(margin, margin, margin, margin)
        self.setSpacing(spacing)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> QLayoutItem:
        return self._items.pop(index)

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect: QRect, *, test_only: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(
            margins.left(),
            margins.top(),
            -margins.right(),
            -margins.bottom(),
        )
        rtl = False
        parent = self.parentWidget()
        if parent is not None:
            rtl = parent.layoutDirection() == Qt.LayoutDirection.RightToLeft
        space = self.spacing()
        x = effective.right() if rtl else effective.x()
        y = effective.y()
        line_height = 0
        for item in self._items:
            hint = item.sizeHint()
            next_x = x - hint.width() if rtl else x + hint.width() + space
            overflow = next_x < effective.x() if rtl else next_x - space > effective.right()
            if overflow and line_height > 0:
                x = effective.right() if rtl else effective.x()
                y = y + line_height + space
                next_x = x - hint.width() if rtl else x + hint.width() + space
                line_height = 0
            if not test_only:
                left = next_x if rtl else x
                item.setGeometry(QRect(QPoint(left, y), hint))
            x = next_x - space if rtl else next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


def wrap_button(button: QWidget) -> None:
    """Allow action buttons to shrink and wrap without clipping Persian labels."""
    button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    button.setMinimumHeight(32)
