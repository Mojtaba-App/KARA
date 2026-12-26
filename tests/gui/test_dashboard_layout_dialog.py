"""Dashboard layout dialog ordering, visibility, and reset tests."""

from PySide6.QtCore import Qt

from kara.presentation.dashboard.layout import (
    DEFAULT_LAYOUT,
    DEFAULT_WIDGET_ORDER,
    DashboardLayout,
    DashboardLayoutDialog,
)


def test_layout_dialog_reorders_toggles_and_restores_widgets(qtbot) -> None:
    initial = DashboardLayout(visible=("clock", "quick_actions"))
    dialog = DashboardLayoutDialog(initial)
    qtbot.addWidget(dialog)
    assert dialog.widget_list.count() == len(DEFAULT_WIDGET_ORDER)
    dialog.widget_list.setCurrentRow(1)

    dialog.move_up_button.click()
    moved = dialog.selected_layout()
    assert moved.order[:2] == ("clock", "search")
    assert moved.visible == initial.visible

    dialog.widget_list.item(1).setCheckState(Qt.CheckState.Unchecked)
    hidden = dialog.selected_layout()
    assert "search" not in hidden.visible
    assert "clock" in hidden.visible

    dialog.restore_button.click()
    assert dialog.selected_layout() == DEFAULT_LAYOUT
