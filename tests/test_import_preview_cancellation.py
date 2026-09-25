from __future__ import annotations

from unittest.mock import Mock


def test_preview_cancelled_returns_dialog_to_idle_state() -> None:
    from src.ui.dialogs.import_dialog import ImportDialog

    dialog = ImportDialog.__new__(ImportDialog)
    dialog._preview_running = True
    dialog.btn_import = Mock()
    dialog.btn_preview = Mock()
    dialog._set_preview_progress = Mock()

    dialog._finish_preview_cancelled()

    assert dialog._preview_running is False
    dialog.btn_import.configure.assert_called_once_with(state="disabled")
    dialog.btn_preview.configure.assert_called_once_with(state="normal")
    dialog._set_preview_progress.assert_called_once_with(0.0, "Preview cancelado.")
