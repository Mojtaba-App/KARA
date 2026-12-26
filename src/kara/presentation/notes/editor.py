"""Constrained rich-text editor that never loads remote note resources."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor, QTextListFormat
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from kara.domain.notes import MAX_TITLE_LENGTH, sanitize_note_html
from kara.presentation.action_icons import apply_action_icon, current_action_colors
from kara.presentation.flow_layout import FlowLayout
from kara.presentation.input_limits import limit_line_edit
from kara.presentation.messages import ask_text
from kara.presentation.notes.colors import (
    apply_note_editor_colors,
    apply_note_title_colors,
    current_note_text_colors,
    neutralize_default_text_colors,
)


class SafeNoteTextEdit(QTextEdit):
    """Rich-text surface that refuses to fetch local or remote resources."""

    def loadResource(self, resource_type: int, name: object) -> object:  # noqa: N802
        """Ignore images and other external resources referenced by note HTML."""
        del resource_type, name
        return None


class NoteEditorWidget(QWidget):
    """Title, constrained body editor, and formatting toolbar."""

    content_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("NoteEditor")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._loading = False
        self._text_color, self._surface_color, self._link_color = current_note_text_colors()

        self.title_input = QLineEdit()
        self.title_input.setObjectName("NoteTitle")
        self.title_input.setPlaceholderText("عنوان یادداشت")
        self.title_input.setAccessibleName("عنوان یادداشت")
        self.title_input.setMinimumHeight(44)
        self.title_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.title_input.setClearButtonEnabled(False)
        limit_line_edit(self.title_input, MAX_TITLE_LENGTH)

        self.body_edit = SafeNoteTextEdit()
        self.body_edit.setObjectName("NoteBody")
        self.body_edit.setAcceptRichText(True)
        self.body_edit.setAccessibleName("متن یادداشت")
        self.body_edit.setPlaceholderText("متن یادداشت را بنویسید…")
        self.body_edit.setMinimumHeight(80)

        toolbar = FlowLayout(spacing=6)
        self.bold_button = self._tool_button("ضخیم", "NoteBold")
        self.italic_button = self._tool_button("ایتالیک", "NoteItalic")
        self.underline_button = self._tool_button("زیرخط", "NoteUnderline")
        self.bullet_button = self._tool_button("فهرست", "NoteBulletList")
        self.number_button = self._tool_button("شماره‌دار", "NoteNumberList")
        self.align_right_button = self._tool_button("راست", "NoteAlignRight")
        self.align_center_button = self._tool_button("وسط", "NoteAlignCenter")
        self.align_left_button = self._tool_button("چپ", "NoteAlignLeft")
        self.color_button = self._tool_button("رنگ متن", "NoteTextColor")
        self.link_button = self._tool_button("پیوند", "NoteLink")
        self.font_size_selector = QComboBox()
        self.font_size_selector.setObjectName("NoteFontSize")
        self.font_size_selector.setAccessibleName("اندازه قلم")
        for size in (10, 12, 14, 18, 22):
            self.font_size_selector.addItem(str(size), size)
        self.font_size_selector.setCurrentIndex(0)

        for widget in (
            self.bold_button,
            self.italic_button,
            self.underline_button,
            self.bullet_button,
            self.number_button,
            self.align_right_button,
            self.align_center_button,
            self.align_left_button,
            self.font_size_selector,
            self.color_button,
            self.link_button,
        ):
            toolbar.addWidget(widget)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.title_input)
        layout.addLayout(toolbar)
        layout.addWidget(self.body_edit, 1)
        self.refresh_action_icons()
        self.apply_theme_colors()

        self.title_input.textChanged.connect(self._emit_changed)
        self.body_edit.textChanged.connect(self._emit_changed)
        self.bold_button.clicked.connect(self._toggle_bold)
        self.italic_button.clicked.connect(self._toggle_italic)
        self.underline_button.clicked.connect(self._toggle_underline)
        self.bullet_button.clicked.connect(
            lambda: self._toggle_list(QTextListFormat.Style.ListDisc)
        )
        self.number_button.clicked.connect(
            lambda: self._toggle_list(QTextListFormat.Style.ListDecimal)
        )
        self.align_right_button.clicked.connect(
            lambda: self.body_edit.setAlignment(Qt.AlignmentFlag.AlignRight)
        )
        self.align_center_button.clicked.connect(
            lambda: self.body_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        )
        self.align_left_button.clicked.connect(
            lambda: self.body_edit.setAlignment(Qt.AlignmentFlag.AlignLeft)
        )
        self.font_size_selector.currentIndexChanged.connect(self._apply_font_size)
        self.color_button.clicked.connect(self._apply_text_color)
        self.link_button.clicked.connect(self._insert_link)

    def refresh_action_icons(
        self,
        *,
        text: str | None = None,
        muted: str | None = None,
        surface: str | None = None,
    ) -> None:
        """Attach related formatting icons to the editor toolbar."""
        resolved_text, resolved_muted, resolved_surface = current_action_colors()
        mapping = (
            (self.bold_button, "bold"),
            (self.italic_button, "italic"),
            (self.underline_button, "underline"),
            (self.bullet_button, "list"),
            (self.number_button, "numbered"),
            (self.align_right_button, "align_right"),
            (self.align_center_button, "align_center"),
            (self.align_left_button, "align_left"),
            (self.color_button, "palette"),
            (self.link_button, "link"),
        )
        for button, icon_name in mapping:
            apply_action_icon(
                button,
                icon_name,
                text=text or resolved_text,
                muted=muted or resolved_muted,
                surface=surface or resolved_surface,
            )
        self.apply_theme_colors(text=text, surface=surface)

    def apply_theme_colors(
        self,
        *,
        text: str | None = None,
        surface: str | None = None,
        link: str | None = None,
    ) -> None:
        """Keep title and body text readable after a theme or content change."""
        resolved_text, resolved_surface, resolved_link = current_note_text_colors()
        self._text_color = text or resolved_text
        self._surface_color = surface or resolved_surface
        self._link_color = link or resolved_link
        was_loading = self._loading
        self._loading = True
        try:
            apply_note_title_colors(
                self.title_input,
                text=self._text_color,
                surface=self._surface_color,
            )
            apply_note_editor_colors(
                self.body_edit,
                text=self._text_color,
                surface=self._surface_color,
                link=self._link_color,
            )
        finally:
            self._loading = was_loading

    def set_content(self, title: str, body_html: str) -> None:
        """Load sanitized content without treating the load as a user edit."""
        self._loading = True
        try:
            self.title_input.setText(title)
            self.body_edit.setHtml(sanitize_note_html(body_html) if body_html else "")
            self.apply_theme_colors(
                text=self._text_color,
                surface=self._surface_color,
                link=self._link_color,
            )
        finally:
            self._loading = False

    def title(self) -> str:
        """Return the current plain-text title."""
        return self.title_input.text()

    def body_html(self) -> str:
        """Return sanitized HTML for persistence."""
        return neutralize_default_text_colors(sanitize_note_html(self.body_edit.toHtml()))

    def set_read_only(self, read_only: bool) -> None:
        """Lock editing for trash and archived inspection when needed."""
        self.title_input.setReadOnly(read_only)
        self.body_edit.setReadOnly(read_only)

    def _tool_button(self, text: str, object_name: str) -> QPushButton:
        button = QPushButton()
        button.setObjectName("NoteFormatButton")
        button.setAccessibleName(text)
        button.setToolTip(text)
        button.setCheckable(False)
        button.setFixedSize(32, 32)
        return button

    def _emit_changed(self) -> None:
        if not self._loading:
            self.content_changed.emit()

    def _merge_format(self, char_format: QTextCharFormat) -> None:
        cursor = self.body_edit.textCursor()
        cursor.mergeCharFormat(char_format)
        self.body_edit.mergeCurrentCharFormat(char_format)
        self.body_edit.setFocus()

    def _toggle_bold(self) -> None:
        char_format = QTextCharFormat()
        weight = (
            QFont.Weight.Normal
            if self.body_edit.fontWeight() == QFont.Weight.Bold
            else QFont.Weight.Bold
        )
        char_format.setFontWeight(weight)
        self._merge_format(char_format)

    def _toggle_italic(self) -> None:
        char_format = QTextCharFormat()
        char_format.setFontItalic(not self.body_edit.fontItalic())
        self._merge_format(char_format)

    def _toggle_underline(self) -> None:
        char_format = QTextCharFormat()
        char_format.setFontUnderline(not self.body_edit.fontUnderline())
        self._merge_format(char_format)

    def _toggle_list(self, style: QTextListFormat.Style) -> None:
        cursor = self.body_edit.textCursor()
        current = cursor.currentList()
        if current is not None and current.format().style() == style:
            block = cursor.blockFormat()
            block.setIndent(0)
            cursor.setBlockFormat(block)
        else:
            cursor.createList(style)
        self.body_edit.setFocus()

    def _apply_font_size(self, _index: int) -> None:
        size = self.font_size_selector.currentData()
        if not isinstance(size, int):
            return
        char_format = QTextCharFormat()
        char_format.setFontPointSize(float(size))
        self._merge_format(char_format)

    def _apply_text_color(self) -> None:
        color = QColorDialog.getColor(parent=self)
        if not color.isValid():
            return
        char_format = QTextCharFormat()
        char_format.setForeground(color)
        self._merge_format(char_format)

    def _insert_link(self) -> None:
        url, accepted = ask_text(self, "پیوند", "نشانی پیوند:")
        if not accepted:
            return
        cleaned = url.strip()
        if not cleaned.casefold().startswith(("http://", "https://", "mailto:")):
            return
        cursor = self.body_edit.textCursor()
        if not cursor.hasSelection():
            cursor.insertText(cleaned)
            cursor.movePosition(
                QTextCursor.MoveOperation.Left,
                QTextCursor.MoveMode.KeepAnchor,
                len(cleaned),
            )
        char_format = QTextCharFormat()
        char_format.setAnchor(True)
        char_format.setAnchorHref(cleaned)
        char_format.setForeground(QColor(self._link_color))
        char_format.setFontUnderline(True)
        cursor.mergeCharFormat(char_format)
        self.body_edit.setTextCursor(cursor)
        self.body_edit.setFocus()
