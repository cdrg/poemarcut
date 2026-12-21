import importlib
import sys
from pathlib import Path

import pytest
from PyQt6.QtCore import QPoint, QRect
from PyQt6.QtGui import QMoveEvent


def _import_gui_in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple:
    monkeypatch.chdir(tmp_path)
    for module_name in ["poemarcut.settings", "poemarcut_gui"]:
        if module_name in sys.modules:
            del sys.modules[module_name]
    settings_mod = importlib.import_module("poemarcut.settings")
    gui_mod = importlib.import_module("poemarcut_gui")
    return settings_mod, gui_mod


class FakeThread:
    def __init__(self, *args: object, **kwargs: object) -> None:
        """Initialize a fake thread for testing."""

    def start(self) -> None:
        pass


def test_move_event_persists_client_geometry_coordinates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _settings_mod, gui_mod = _import_gui_in_tmp(tmp_path, monkeypatch)
    monkeypatch.setattr(gui_mod.threading, "Thread", FakeThread)

    window = gui_mod.PoEMarcutGUI()
    window._settings_cache = window.settings_manager.settings

    expected_geometry = QRect(100, 150, 450, 400)
    frame_geometry = QRect(100, 170, 470, 440)

    monkeypatch.setattr(gui_mod.PoEMarcutGUI, "geometry", lambda _: expected_geometry)
    monkeypatch.setattr(gui_mod.PoEMarcutGUI, "frameGeometry", lambda _: frame_geometry)

    event = QMoveEvent(QPoint(expected_geometry.x(), expected_geometry.y()), QPoint(0, 0))
    window.moveEvent(event)
    window._flush_cached_settings()

    assert window.settings_manager.settings.gui.position.x == expected_geometry.x()
    assert window.settings_manager.settings.gui.position.y == expected_geometry.y()


def test_duplicate_controls_and_notice(tmp_path, monkeypatch, qapp):
    from PyQt6.QtCore import Qt

    _, gui_mod = _import_gui_in_tmp(tmp_path, monkeypatch)
    monkeypatch.setattr(gui_mod.threading, "Thread", FakeThread)
    monkeypatch.setattr(gui_mod.keyboard, "start_listener", lambda **kwargs: object())
    window = gui_mod.PoEMarcutGUI()
    window.settings_window.adjustSize()
    assert window.enter_after_cb.x() == window.duplicate_cb.x() == window.duplicate_minutes.x()
    assert window.duplicate_cb.geometry().bottom() < window.duplicate_minutes.y()
    assert window.duplicate_minutes.geometry().bottom() < window.price_delay_le.y()
    assert not window.duplicate_minutes.isEnabled()
    window.duplicate_cb.click()
    assert window.duplicate_minutes.isEnabled()
    window.duplicate_minutes.setValue(10)
    window._flush_cached_settings()
    logic = window.settings_manager.reload_settings().logic
    assert logic.duplicate_protection and logic.duplicate_minutes == 10
    area = qapp.primaryScreen().availableGeometry()
    pointer = area.center()
    monkeypatch.setattr(gui_mod.QCursor, "pos", lambda: pointer)
    window.price_notice.emit("Duplicate")
    toast = window._price_toast
    assert toast.x() + toast.width() // 2 == pointer.x()
    assert toast.y() + toast.height() == pointer.y() - 14
    assert toast.font().pointSize() == 13
    for pointer in (area.topLeft(), area.topRight()):
        window.price_notice.emit("Already repriced. Shift+F1 to override once.")
        assert area.contains(toast.geometry())
        assert toast.y() > pointer.y()
    assert toast.isVisible()
    assert toast.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    assert toast.windowFlags() & Qt.WindowType.WindowTransparentForInput
    assert window._toast_timer.isActive()
    window._toast_timer.timeout.emit()
    assert not toast.isVisible()


def test_currency_and_league_rows_align_when_resized(tmp_path, monkeypatch, qapp):
    _, gui_mod = _import_gui_in_tmp(tmp_path, monkeypatch)
    monkeypatch.setattr(gui_mod.threading, "Thread", FakeThread)
    monkeypatch.setattr(gui_mod.keyboard, "start_listener", lambda **kwargs: object())
    window = gui_mod.PoEMarcutGUI()
    panel = window.settings_window
    pairs = [
        (window.p1c_list_widget, window.p1l_list_widget),
        (window.add_poe1_currency_button, window.get_poe1_leagues_button),
        (window.p2c_list_widget, window.p2l_list_widget),
        (window.add_poe2_currency_button, window.get_poe2_leagues_button),
        (window.active_game_le, window.active_league_le),
    ]
    for extra in (0, 157):
        panel.resize(panel.minimumSizeHint().width() + extra, panel.sizeHint().height() + extra)
        panel.layout().setGeometry(panel.rect())
        for left, right in pairs:
            assert left.y() == right.y()
            assert left.height() == right.height()
            assert left.geometry().right() < right.x()
