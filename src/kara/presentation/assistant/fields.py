"""Attach assistant actions to eligible text inputs."""

from __future__ import annotations

from typing import cast

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QHBoxLayout,
    QLayout,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QStyleFactory,
    QTextEdit,
    QWidget,
)

from kara.domain.assistant import TASK_REWRITE, TASK_SORT, TASK_SUGGEST
from kara.presentation.action_icons import apply_action_icon, current_action_colors
from kara.presentation.assistant.controller import AssistantController
from kara.presentation.icons import action_icon
from kara.presentation.messages import ask_confirm, show_warning

SKIP_ASSISTANT_PROPERTY = "karaSkipAssistant"
_ATTACHED_PROPERTY = "karaAssistantAttached"
_TASK_ICONS = {
    TASK_SUGGEST: "spark",
    TASK_REWRITE: "edit",
    TASK_SORT: "list",
}


def mark_skip_assistant(widget: QWidget) -> None:
    """Exclude structured, secret, or search-only fields from assistant actions."""
    widget.setProperty(SKIP_ASSISTANT_PROPERTY, True)


def apply_assistant_menu_style(menu: QMenu) -> None:
    """Keep the field-assist menu readable in both light and dark themes."""
    text, muted, surface = current_action_colors()
    application = QApplication.instance()
    highlight = surface
    selected_text = text
    border = muted
    if isinstance(application, QApplication):
        palette = application.palette()
        highlight = palette.color(QPalette.ColorRole.Highlight).name()
        selected_text = palette.color(QPalette.ColorRole.HighlightedText).name()
        border = palette.color(QPalette.ColorRole.Mid).name() or muted
    menu.setObjectName("AssistantFieldMenu")
    fusion = QStyleFactory.create("Fusion")
    if fusion is not None:
        menu.setStyle(fusion)
    menu_palette = menu.palette()
    menu_palette.setColor(QPalette.ColorRole.Window, QColor(surface))
    menu_palette.setColor(QPalette.ColorRole.Base, QColor(surface))
    menu_palette.setColor(QPalette.ColorRole.WindowText, QColor(text))
    menu_palette.setColor(QPalette.ColorRole.Text, QColor(text))
    menu_palette.setColor(QPalette.ColorRole.ButtonText, QColor(text))
    menu_palette.setColor(QPalette.ColorRole.Highlight, QColor(highlight))
    menu_palette.setColor(QPalette.ColorRole.HighlightedText, QColor(selected_text))
    menu.setPalette(menu_palette)
    menu.setStyleSheet(
        f"""
        QMenu#AssistantFieldMenu {{
            background-color: {surface};
            color: {text};
            border: 1px solid {border};
            padding: 6px;
        }}
        QMenu#AssistantFieldMenu::item {{
            color: {text};
            background-color: transparent;
            padding: 7px 28px 7px 12px;
        }}
        QMenu#AssistantFieldMenu::item:selected {{
            background-color: {highlight};
            color: {selected_text};
        }}
        QMenu#AssistantFieldMenu::item:disabled {{
            color: {muted};
        }}
        """
    )


def install_field_assist(root: QWidget, controller: AssistantController, section: str) -> None:
    """Add a compact assistant button beside eligible inputs under ``root``."""
    prefs = controller.service.snapshot(controller.profile_id)
    if not prefs.assistant_field_assist:
        return
    children = cast(list[QWidget], list(root.findChildren(QWidget)))
    for widget in children:
        if not _eligible(widget) or widget.property(_ATTACHED_PROPERTY):
            continue
        _attach(widget, controller, section)


def _eligible(widget: QWidget) -> bool:
    if widget.property(SKIP_ASSISTANT_PROPERTY):
        return False
    if isinstance(widget, QLineEdit):
        if widget.echoMode() != QLineEdit.EchoMode.Normal or widget.isReadOnly():
            return False
        return True
    if isinstance(widget, QPlainTextEdit | QTextEdit):
        return not widget.isReadOnly()
    return False


def _current_text(widget: QWidget) -> str:
    if isinstance(widget, QLineEdit):
        selected = widget.selectedText()
        return selected or widget.text()
    if isinstance(widget, QTextEdit):
        cursor = widget.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n")
        return selected or widget.toPlainText()
    if isinstance(widget, QPlainTextEdit):
        cursor = widget.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n")
        return selected or widget.toPlainText()
    return ""


def _apply_text(widget: QWidget, text: str) -> None:
    if isinstance(widget, QLineEdit):
        if widget.selectedText():
            widget.insert(text)
        else:
            widget.setText(text)
        return
    if isinstance(widget, QPlainTextEdit | QTextEdit):
        cursor = widget.textCursor()
        if cursor.hasSelection():
            cursor.insertText(text)
        else:
            widget.setPlainText(text)


def _attach(widget: QWidget, controller: AssistantController, section: str) -> None:
    button = QPushButton()
    button.setObjectName("AssistantFieldButton")
    button.setAccessibleName("پیشنهاد دستیار برای این فیلد")
    button.setToolTip("پیشنهاد، بهینه‌سازی یا مرتب‌سازی با دستیار")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setFixedSize(32, 32)
    button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    apply_action_icon(button, "spark", size=15)
    placed = _place_beside(widget, button)
    if not placed:
        button.setParent(widget)
        button.move(4, 4)
    button.show()
    widget.setProperty(_ATTACHED_PROPERTY, True)

    def _open_menu() -> None:
        menu = QMenu(button)
        apply_assistant_menu_style(menu)
        text_color, _muted, _surface = current_action_colors()
        for task in (TASK_SUGGEST, TASK_REWRITE, TASK_SORT):
            action = menu.addAction(controller.task_label(task))
            icon_name = _TASK_ICONS.get(task)
            if icon_name is not None:
                action.setIcon(QIcon(action_icon(icon_name, text_color, 16)))
            action.triggered.connect(
                lambda _checked=False, chosen=task: _run(widget, controller, section, chosen)
            )
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    button.clicked.connect(_open_menu)
    widget._kara_assist_button = button  # type: ignore[attr-defined]


def _containing_layout(widget: QWidget) -> QLayout | None:
    parent = widget.parentWidget()
    if parent is None:
        return None
    return _search_layout(parent.layout(), widget)


def _search_layout(layout: QLayout | None, widget: QWidget) -> QLayout | None:
    if layout is None:
        return None
    if isinstance(layout, QFormLayout):
        row_index = cast(tuple[int, object], layout.getWidgetPosition(widget))[0]
        if row_index >= 0:
            return layout
    elif layout.indexOf(widget) >= 0:
        return layout
    for index in range(layout.count()):
        item = layout.itemAt(index)
        child = item.layout() if item is not None else None
        found = _search_layout(child, widget)
        if found is not None:
            return found
    return None


def _place_beside(widget: QWidget, button: QPushButton) -> bool:
    parent = widget.parentWidget()
    layout = _containing_layout(widget)
    if parent is None or layout is None:
        return False
    host = QWidget(parent)
    host.setObjectName("AssistantFieldHost")
    row = QHBoxLayout(host)
    row.setDirection(QHBoxLayout.Direction.LeftToRight)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(6)
    if isinstance(layout, QFormLayout):
        position = cast(tuple[int, QFormLayout.ItemRole], layout.getWidgetPosition(widget))
        row_index, role = position
        if row_index < 0:
            host.deleteLater()
            return False
        layout.removeWidget(widget)
        widget.setParent(host)
        row.addWidget(button)
        row.addWidget(widget, 1)
        layout.setWidget(row_index, role, host)
        return True
    index = layout.indexOf(widget)
    insert = getattr(layout, "insertWidget", None)
    remove = getattr(layout, "removeWidget", None)
    if index < 0 or not callable(insert) or not callable(remove):
        host.deleteLater()
        return False
    remove(widget)
    widget.setParent(host)
    row.addWidget(button)
    row.addWidget(widget, 1)
    insert(index, host)
    return True


def _run(
    widget: QWidget,
    controller: AssistantController,
    section: str,
    task: str,
) -> None:
    text = _current_text(widget).strip()
    if not text:
        show_warning(widget, "دستیار", "متنی در این فیلد نیست.")
        return

    def _on_success(result: str) -> None:
        controller.finished.disconnect(_on_success)
        controller.failed.disconnect(_on_failure)
        if ask_confirm(
            widget,
            "اعمال پیشنهاد دستیار",
            f"متن پیشنهادی جایگزین شود؟\n\n{result[:400]}",
            accept_text="اعمال",
            reject_text="انصراف",
        ):
            _apply_text(widget, result)

    def _on_failure(message: str) -> None:
        controller.finished.disconnect(_on_success)
        controller.failed.disconnect(_on_failure)
        show_warning(widget, "دستیار", message)

    controller.finished.connect(_on_success)
    controller.failed.connect(_on_failure)
    controller.run_task(widget, task, text, section=section)
