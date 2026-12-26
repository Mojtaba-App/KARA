"""Reusable, theme-aware presentation components."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class CardFrame(QFrame):
    """Surface container that follows shared design-system card tokens."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.content_layout = QVBoxLayout(self)
        self.content_layout.setContentsMargins(24, 22, 24, 22)
        self.content_layout.setSpacing(10)


class EmptyState(CardFrame):
    """Accessible title and explanatory text for a not-yet-populated section."""

    def __init__(self, title: str, description: str) -> None:
        super().__init__()
        self.setObjectName("EmptyState")
        self.setMinimumHeight(260)
        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("EmptyStateTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)

        self.description_label = QLabel(description)
        self.description_label.setObjectName("MutedText")
        self.description_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.description_label.setWordWrap(True)
        self.description_label.setMaximumWidth(560)

        self.content_layout.addWidget(self.title_label)
        self.content_layout.addWidget(self.description_label)
