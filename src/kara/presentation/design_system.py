"""Shared visual tokens and application-wide theme management."""

from dataclasses import dataclass
from enum import StrEnum

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


class ThemeMode(StrEnum):
    """Supported application theme preferences."""

    LIGHT = "light"
    DARK = "dark"
    SYSTEM = "system"


@dataclass(frozen=True, slots=True)
class ThemeTokens:
    """Semantic colors used by the shared Qt stylesheet and palette."""

    background: str
    surface: str
    sidebar: str
    primary: str
    secondary: str
    text: str
    muted: str
    danger: str
    warning: str
    border: str
    hover: str
    selected: str
    status_success: str
    status_warning: str
    status_danger: str


LIGHT_TOKENS = ThemeTokens(
    background="#F5F7FA",
    surface="#FFFFFF",
    sidebar="#FFFFFF",
    primary="#2563EB",
    secondary="#14B8A6",
    text="#1E293B",
    muted="#64748B",
    danger="#EF4444",
    warning="#D97706",
    border="#E2E8F0",
    hover="#F1F5F9",
    selected="#EFF6FF",
    status_success="#0F766E",
    status_warning="#B45309",
    status_danger="#B91C1C",
)

DARK_TOKENS = ThemeTokens(
    background="#0B1220",
    surface="#111827",
    sidebar="#0F172A",
    primary="#60A5FA",
    secondary="#2DD4BF",
    text="#E2E8F0",
    muted="#94A3B8",
    danger="#F87171",
    warning="#FBBF24",
    border="#334155",
    hover="#1E293B",
    selected="#172554",
    status_success="#2DD4BF",
    status_warning="#FBBF24",
    status_danger="#F87171",
)


@dataclass(frozen=True, slots=True)
class DisplayPreferences:
    """Appearance overrides applied on top of the light/dark token set."""

    accent: str = ""
    background: str = ""
    font_size: int = 10
    density: str = "comfortable"
    radius: int = 8
    animations: bool = True


class ThemeManager(QObject):
    """Apply light, dark, or current-system colors to one Qt application."""

    theme_changed = Signal(object)

    def __init__(self, application: QApplication, font_family: str) -> None:
        super().__init__(application)
        self._application = application
        self._font_family = font_family
        self._mode = ThemeMode.SYSTEM
        self._display = DisplayPreferences()
        style_hints = application.styleHints()
        color_scheme_signal = getattr(style_hints, "colorSchemeChanged", None)
        if color_scheme_signal is not None:
            color_scheme_signal.connect(self._on_system_color_scheme_changed)

    @property
    def mode(self) -> ThemeMode:
        """Return the selected preference, including ``system`` when selected."""
        return self._mode

    @property
    def active_tokens(self) -> ThemeTokens:
        """Return tokens currently resolved from the selected mode."""
        return self._resolved_tokens()

    def apply(self, mode: ThemeMode | str) -> None:
        """Validate and apply a theme preference to the Qt application."""
        try:
            self._mode = ThemeMode(mode)
        except (TypeError, ValueError) as exc:
            raise ValueError("Theme mode must be light, dark, or system.") from exc
        self._apply_resolved_theme()
        self.theme_changed.emit(self._mode)

    def apply_display(self, display: DisplayPreferences) -> None:
        """Apply font size, density, radius, and optional color overrides."""
        self._display = display
        self._apply_resolved_theme()

    def _resolved_mode(self) -> ThemeMode:
        if self._mode is not ThemeMode.SYSTEM:
            return self._mode
        scheme = self._application.styleHints().colorScheme()
        return ThemeMode.DARK if scheme == Qt.ColorScheme.Dark else ThemeMode.LIGHT

    @staticmethod
    def _tokens_for(mode: ThemeMode) -> ThemeTokens:
        return DARK_TOKENS if mode is ThemeMode.DARK else LIGHT_TOKENS

    def _apply_resolved_theme(self) -> None:
        tokens = self._resolved_tokens()
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, QColor(tokens.background))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(tokens.text))
        palette.setColor(QPalette.ColorRole.Base, QColor(tokens.surface))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(tokens.background))
        palette.setColor(QPalette.ColorRole.Text, QColor(tokens.text))
        palette.setColor(QPalette.ColorRole.Button, QColor(tokens.surface))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor(tokens.text))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(tokens.primary))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(tokens.surface))
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(tokens.muted))
        self._application.setPalette(palette)
        self._application.setStyleSheet(self._stylesheet(tokens))

    def _resolved_tokens(self) -> ThemeTokens:
        tokens = self._tokens_for(self._resolved_mode())
        accent = self._display.accent or tokens.primary
        background = self._display.background or tokens.background
        return ThemeTokens(
            background=background,
            surface=tokens.surface,
            sidebar=tokens.sidebar,
            primary=accent,
            secondary=tokens.secondary,
            text=tokens.text,
            muted=tokens.muted,
            danger=tokens.danger,
            warning=tokens.warning,
            border=tokens.border,
            hover=tokens.hover,
            selected=tokens.selected,
            status_success=tokens.status_success,
            status_warning=tokens.status_warning,
            status_danger=tokens.status_danger,
        )

    def _stylesheet(self, tokens: ThemeTokens) -> str:
        family = self._font_family.replace("\\", "\\\\").replace('"', '\\"')
        radius = self._display.radius
        padding = "6px 8px" if self._display.density == "compact" else "8px 10px"
        button_padding = "7px 12px" if self._display.density == "compact" else "9px 14px"
        return f"""
            QWidget {{
                color: {tokens.text};
                font-family: "{family}";
                font-size: {self._display.font_size}pt;
            }}
            QMainWindow, QWidget#AppRoot, QWidget#ContentArea {{
                background-color: {tokens.background};
            }}
            QFrame#Sidebar {{
                background-color: {tokens.sidebar};
                border-left: 1px solid {tokens.border};
            }}
            QWidget#BrandRow {{
                background-color: transparent;
            }}
            QLabel#AppBrand {{
                color: {tokens.primary};
                font-size: 12pt;
                font-weight: 700;
                background-color: transparent;
                qproperty-alignment: 'AlignRight | AlignVCenter';
            }}
            QLabel#AppBrandIcon {{
                background-color: transparent;
            }}
            QLabel#SectionTitle {{
                color: {tokens.text};
                font-size: 18pt;
                font-weight: 700;
                qproperty-alignment: 'AlignRight | AlignAbsolute | AlignVCenter';
            }}
            QLabel#ContactsPageHint, QLabel#NotesPageHint, QLabel#RemindersPageHint,
            QLabel#ContactTransferHint, QLabel#SettingsPageHint {{
                color: {tokens.muted};
                font-size: {self._display.font_size}pt;
                qproperty-alignment: 'AlignRight | AlignAbsolute | AlignVCenter';
            }}
            QLabel#SettingsSectionTitle {{
                color: {tokens.text};
                font-size: {self._display.font_size + 3}pt;
                font-weight: 700;
                qproperty-alignment: 'AlignRight | AlignAbsolute | AlignVCenter';
            }}
            QFrame#ContactsFilterBar, QFrame#ContactsToolbar,
            QFrame#NotesFilterBar, QFrame#NotesToolbar,
            QFrame#NotesListCard, QFrame#NotesEditorCard,
            QFrame#RemindersFilterBar, QFrame#RemindersToolbar,
            QFrame#RemindersListCard, QFrame#RemindersDetailsCard,
            QFrame#ContactTransferCard, QFrame#SettingsNavCard,
            QFrame#SettingsContentCard, QFrame#SettingsToolbar,
            QFrame#AboutHero, QFrame#AboutContactCard {{
                background-color: {tokens.surface};
                border: 1px solid {tokens.border};
                border-radius: {radius + 4}px;
            }}
            QLabel#AboutTitle {{
                color: {tokens.primary};
                font-size: {self._display.font_size + 8}pt;
                font-weight: 700;
            }}
            QLabel#AboutVersion {{
                color: {tokens.text};
                font-weight: 600;
            }}
            QLabel#AboutRepoValue, QLabel#AboutIssuesValue, QLabel#AboutEmailValue {{
                color: {tokens.primary};
                padding: 4px 0;
            }}
            QLabel#AboutLogo {{
                background-color: transparent;
            }}
            QListWidget#SettingsSections {{
                background-color: transparent;
                border: none;
                padding: 4px;
            }}
            QListWidget#SettingsSections::item {{
                padding: 8px 10px;
                border-radius: {radius}px;
            }}
            QListWidget#SettingsSections::item:selected {{
                background-color: {tokens.selected};
                color: {tokens.primary};
                font-weight: 600;
            }}
            QLineEdit#NoteTitle {{
                color: {tokens.text};
                background-color: {tokens.surface};
                font-size: {self._display.font_size + 2}pt;
                font-weight: 600;
                padding: 8px 12px;
                min-height: 28px;
            }}
            QTextEdit#NoteBody {{
                color: {tokens.text};
                background-color: {tokens.surface};
                selection-background-color: {tokens.selected};
                selection-color: {tokens.text};
            }}
            QWidget#NoteEditor[fresh="true"] {{
                border: 2px solid {tokens.primary};
                border-radius: {radius + 2}px;
            }}
            QPushButton#PrimaryAction[justCreated="true"] {{
                border: 2px solid {tokens.text};
            }}
            QWidget#ContactMorePanel {{
                background-color: transparent;
            }}
            QScrollArea#ContactFormScroll, QScrollArea#NotesPageScroll,
            QScrollArea#RemindersPageScroll, QScrollArea#ContactTransferScroll,
            QScrollArea#SettingsPageScroll, QScrollArea#SettingsSectionScroll {{
                background-color: transparent;
                border: none;
            }}
            QLabel#ThemeLabel, QLabel#MutedText {{
                color: {tokens.muted};
            }}
            QLabel#StatusInfo {{
                color: {tokens.primary};
                font-weight: 600;
            }}
            QLabel#StatusSuccess {{
                color: {tokens.status_success};
                font-weight: 600;
            }}
            QLabel#StatusWarning {{
                color: {tokens.status_warning};
                font-weight: 600;
            }}
            QLabel#StatusError, QLabel#FormError {{
                color: {tokens.status_danger};
                font-weight: 600;
            }}
            QPushButton#NavItem {{
                background-color: transparent;
                border: 1px solid transparent;
                border-radius: 9px;
                color: {tokens.text};
                padding: 0px;
                text-align: right;
            }}
            QLabel#NavItemIcon {{
                background-color: transparent;
            }}
            QLabel#NavItemLabel {{
                color: {tokens.text};
                background-color: transparent;
                padding: 4px 2px;
            }}
            QPushButton#NavItem[active="true"] QLabel#NavItemLabel {{
                color: {tokens.primary};
                font-weight: 650;
            }}
            QPushButton#NavItem:hover {{
                background-color: {tokens.hover};
            }}
            QPushButton#NavItem:focus {{
                border: 2px solid {tokens.primary};
            }}
            QPushButton#NavItem[active="true"] {{
                background-color: {tokens.selected};
                color: {tokens.primary};
                font-weight: 650;
            }}
            QComboBox, QLineEdit, QTextEdit, QPlainTextEdit, QListWidget {{
                background-color: {tokens.surface};
                border: 1px solid {tokens.border};
                border-radius: {radius}px;
                padding: {padding};
                min-height: 20px;
            }}
            QComboBox:hover, QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover,
            QListWidget:hover {{
                border-color: {tokens.muted};
            }}
            QComboBox:focus, QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
            QListWidget:focus, QSpinBox:focus {{
                border: 2px solid {tokens.primary};
            }}
            QListWidget::item:selected {{
                background-color: {tokens.selected};
                color: {tokens.primary};
            }}
            QComboBox QAbstractItemView {{
                background-color: {tokens.surface};
                color: {tokens.text};
                selection-background-color: {tokens.selected};
                selection-color: {tokens.primary};
                border: 1px solid {tokens.border};
            }}
            QMenu {{
                background-color: {tokens.surface};
                color: {tokens.text};
                border: 1px solid {tokens.border};
                padding: 6px;
            }}
            QMenu::item {{
                color: {tokens.text};
                background-color: transparent;
                padding: 7px 28px 7px 12px;
            }}
            QMenu::item:selected {{
                background-color: {tokens.selected};
                color: {tokens.primary};
            }}
            QMenu::item:disabled {{
                color: {tokens.muted};
            }}
            QMenu::separator {{
                height: 1px;
                background: {tokens.border};
                margin: 4px 8px;
            }}
            QMenu::icon {{
                padding-left: 8px;
            }}
            QFrame#Card, QFrame#EmptyState, QFrame#DashboardClockCard,
            QFrame#DashboardSearchCard, QFrame#StatisticCard {{
                background-color: {tokens.surface};
                border: 1px solid {tokens.border};
                border-radius: {radius + 6}px;
            }}
            QFrame#StatisticCard:hover, QFrame#StatisticCard:focus {{
                border: 2px solid {tokens.primary};
            }}
            QLabel#EmptyStateTitle, QLabel#WidgetHeading {{
                color: {tokens.text};
                font-size: 16pt;
                font-weight: 600;
            }}
            QLabel#DashboardGreeting {{
                color: {tokens.text};
                font-size: 20pt;
                font-weight: 700;
            }}
            QLabel#DashboardClockTime {{
                color: {tokens.primary};
                font-size: 36pt;
                font-weight: 700;
            }}
            QLabel#MiniClockTime {{
                color: {tokens.primary};
                font-size: 22pt;
                font-weight: 700;
            }}
            QLabel#FloatingClockTime {{
                color: {tokens.primary};
                font-size: 24pt;
                font-weight: 700;
            }}
            QLabel#DashboardWeekday {{
                color: {tokens.text};
                font-size: 14pt;
                font-weight: 600;
            }}
            QLabel#DashboardDate {{
                color: {tokens.text};
                font-size: 12pt;
            }}
            QLabel#StatisticValue {{
                color: {tokens.primary};
                font-size: 22pt;
                font-weight: 700;
            }}
            QListWidget#DashboardSearchResults, QListWidget#DashboardRemindersList,
            QListWidget#DashboardPinnedNotesList, QListWidget#DashboardFavoritesList,
            QListWidget#DashboardRecentList {{
                min-height: 120px;
            }}
            QLabel#StatisticTitle {{
                color: {tokens.text};
                font-weight: 600;
            }}
            QPushButton {{
                background-color: {tokens.hover};
                border: 1px solid {tokens.border};
                border-radius: {radius + 1}px;
                color: {tokens.text};
                padding: {button_padding};
                min-height: 28px;
                font-weight: 500;
            }}
            QPushButton:hover {{
                border-color: {tokens.muted};
            }}
            QPushButton:disabled {{
                color: {tokens.muted};
                background-color: {tokens.background};
            }}
            QPushButton#PrimaryAction, QPushButton#SecondaryAction, QPushButton#DangerAction,
            QPushButton#CancelAction {{
                border-radius: {radius + 1}px;
                padding: {button_padding};
            }}
            QPushButton#PrimaryAction {{
                background-color: {tokens.primary};
                border: 1px solid {tokens.primary};
                color: {tokens.surface};
                font-weight: 600;
            }}
            QPushButton#PrimaryAction:hover {{
                border: 2px solid {tokens.text};
            }}
            QPushButton#PrimaryAction:pressed {{
                background-color: {tokens.selected};
                color: {tokens.primary};
            }}
            QPushButton#NoteFormatButton {{
                background-color: {tokens.hover};
                border: 1px solid {tokens.border};
                padding: 4px;
                min-height: 28px;
                min-width: 28px;
            }}
            QPushButton#SecondaryAction {{
                background-color: {tokens.hover};
                border: 1px solid {tokens.border};
                color: {tokens.text};
            }}
            QPushButton#DangerAction {{
                background-color: {tokens.danger};
                border: 1px solid {tokens.danger};
                color: {tokens.surface};
                font-weight: 700;
            }}
            QPushButton#DangerAction:hover {{
                border: 2px solid {tokens.text};
            }}
            QWidget#AssistantLauncherHost {{
                background-color: transparent;
            }}
            QPushButton#AssistantLauncher {{
                background-color: transparent;
                border: 1px solid transparent;
                border-radius: 18px;
                padding: 4px;
            }}
            QPushButton#AssistantLauncher:hover {{
                background-color: {tokens.hover};
                border: 1px solid {tokens.border};
            }}
            QPushButton#AssistantLauncher:focus {{
                border: 2px solid {tokens.primary};
            }}
            QPushButton#AssistantSendButton {{
                background-color: {tokens.secondary};
                border: 1px solid {tokens.secondary};
                color: {tokens.surface};
                border-radius: 21px;
                padding: 0px;
                min-width: 42px;
                min-height: 42px;
            }}
            QPushButton#AssistantSendButton:hover {{
                border: 2px solid {tokens.text};
            }}
            QPushButton#AssistantSendButton:disabled {{
                background-color: {tokens.muted};
                border: 1px solid {tokens.muted};
            }}
            QPushButton#AssistantFieldButton {{
                background-color: {tokens.hover};
                border: 1px solid {tokens.border};
                border-radius: 8px;
                padding: 0px;
                min-width: 32px;
                min-height: 32px;
                max-width: 32px;
                max-height: 32px;
            }}
            QWidget#AssistantFieldHost {{
                background-color: transparent;
            }}
            QFrame#AssistantTurn {{
                background-color: transparent;
                border: none;
            }}
            QFrame#AssistantBubble[kind="question"] {{
                background-color: {tokens.selected};
                border: 1px solid {tokens.primary};
                border-radius: 12px;
            }}
            QFrame#AssistantBubble[kind="answer"] {{
                background-color: {tokens.hover};
                border: 1px solid {tokens.secondary};
                border-radius: 12px;
            }}
            QLabel#AssistantBubbleRole {{
                font-weight: 700;
            }}
            QFrame#AssistantTurnDivider {{
                background-color: {tokens.border};
                border: none;
                max-height: 1px;
            }}
            QScrollArea#AssistantHistory {{
                background-color: {tokens.surface};
                border: 1px solid {tokens.border};
                border-radius: {radius + 2}px;
            }}
            QPushButton#ExitAction {{
                background-color: {self._exit_fill()};
                border: 1px solid {self._exit_fill()};
                color: {self._exit_text()};
                font-weight: 700;
                border-radius: 9px;
                padding: 0px;
                text-align: right;
            }}
            QLabel#ExitItemIcon, QLabel#ExitItemLabel {{
                background-color: transparent;
                color: {self._exit_text()};
                font-weight: 700;
            }}
            QPushButton#ExitAction:hover {{
                border: 2px solid {tokens.text};
            }}
            QPushButton#ExitAction:focus {{
                border: 2px solid {tokens.primary};
            }}
            QPushButton#CancelAction {{
                background-color: transparent;
                border: 1px solid {tokens.muted};
                color: {tokens.text};
                font-weight: 600;
            }}
            QPushButton#PrimaryAction:focus, QPushButton#SecondaryAction:focus,
            QPushButton#DangerAction:focus, QPushButton#CancelAction:focus,
            QPushButton#ExitAction:focus, QPushButton:focus {{
                border: 2px solid {tokens.primary};
            }}
            QCheckBox:focus {{
                color: {tokens.primary};
            }}
            QDialog, QInputDialog, QWidget#AppMessageDialog, QWidget#MiniModeWindow,
            QWidget#QuickNoteWindow, QWidget#FloatingClockWindow {{
                background-color: {tokens.surface};
            }}
            QLabel#MessageTitle {{
                font-size: 13pt;
                font-weight: 700;
            }}
            QLabel#MessageBody {{
                font-size: {self._display.font_size}pt;
            }}
            QLabel#MessageBadge {{
                font-weight: 700;
                padding: 2px 0px;
            }}
            QLabel#MessageBadge[kind="info"], QLabel#MessageBadge[kind="question"] {{
                color: {tokens.primary};
            }}
            QLabel#MessageBadge[kind="success"] {{
                color: {tokens.status_success};
            }}
            QLabel#MessageBadge[kind="warning"] {{
                color: {tokens.status_warning};
            }}
            QLabel#MessageBadge[kind="error"], QLabel#MessageBadge[kind="danger"] {{
                color: {tokens.status_danger};
            }}
            QFrame#MessageAccent[kind="info"], QFrame#MessageAccent[kind="question"] {{
                background-color: {tokens.primary};
            }}
            QFrame#MessageAccent[kind="success"] {{
                background-color: {tokens.secondary};
            }}
            QFrame#MessageAccent[kind="warning"] {{
                background-color: {tokens.warning};
            }}
            QFrame#MessageAccent[kind="error"], QFrame#MessageAccent[kind="danger"] {{
                background-color: {tokens.danger};
            }}
            QTableWidget, QListWidget, QHeaderView::section, QTableWidget#ContactsTable {{
                font-size: {self._display.font_size}pt;
            }}
            QTableWidget#ContactsTable {{
                background-color: {tokens.surface};
                border: 1px solid {tokens.border};
                border-radius: {radius + 4}px;
                gridline-color: {tokens.border};
            }}
            QCheckBox {{
                font-size: {self._display.font_size}pt;
                spacing: 8px;
            }}
            QHeaderView::section {{
                background-color: {tokens.hover};
                color: {tokens.text};
                padding: 6px 8px;
                border: none;
                font-weight: 600;
            }}
            QSpinBox {{
                background-color: {tokens.surface};
                border: 1px solid {tokens.border};
                border-radius: {radius}px;
                padding: {padding};
                min-height: 20px;
            }}
        """

    def _exit_fill(self) -> str:
        return "#FB923C" if self._resolved_mode() is ThemeMode.DARK else "#C2410C"

    def _exit_text(self) -> str:
        return DARK_TOKENS.background if self._resolved_mode() is ThemeMode.DARK else "#FFFFFF"

    def _on_system_color_scheme_changed(self, *_arguments: object) -> None:
        if self._mode is ThemeMode.SYSTEM:
            self._apply_resolved_theme()
            self.theme_changed.emit(self._mode)
