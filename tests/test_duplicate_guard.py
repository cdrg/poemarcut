from unittest.mock import MagicMock

import pytest
from pynput.keyboard import Key, KeyCode

from poemarcut import keyboard as kb


def test_price_identity_and_expiry(monkeypatch):
    guard = kb.DuplicateGuard()
    clock = MagicMock(return_value=100)
    monkeypatch.setattr(kb.time, "time", clock)

    def copy(price, currency, roll=10):
        text = f"Unique Ring\n+{roll} Life\nNote: ~price {price} {currency}"
        guard.prepare(2, "Test", text, 5, price=price, currency=currency, force=False)
        return guard.duplicate

    assert not copy(1, "divine")
    guard.pasted(90, "exalted", manual=False)
    clock.return_value = 399
    assert not copy(1, "divine")
    assert copy(90, "exalted")
    assert not copy(90, "divine")
    assert not copy(91, "exalted")
    assert not copy(90, "exalted", 11)
    clock.return_value = 400
    assert not copy(90, "exalted")


def test_restart_preserves_remaining_interval(tmp_path, monkeypatch):
    path = tmp_path / "repriced-items.json"
    clock = MagicMock(return_value=1000)
    monkeypatch.setattr(kb.time, "time", clock)

    def restart(price, minutes=5, *, force=False):
        guard = kb.DuplicateGuard(path)
        guard.prepare(2, "Test", "Unique Ring", minutes, price=price, currency="chaos", force=force)
        return guard

    restart(100).pasted(90, None, manual=False)
    assert "Unique Ring" not in path.read_text()
    clock.return_value = 1299
    assert restart(90).duplicate
    assert not restart(100).duplicate
    assert not restart(90, force=True).duplicate
    clock.return_value = 1300
    assert restart(90, 10).duplicate
    assert not restart(90).duplicate
    assert not kb.DuplicateGuard(path).recent


def test_unavailable_history_keeps_in_memory_protection(tmp_path):
    guard = kb.DuplicateGuard(tmp_path / "missing" / "history.json")
    guard.prepare(2, "Test", "Ring", 5, price=100, currency="chaos", force=False)
    guard.pasted(90, None, manual=False)
    guard.prepare(2, "Test", "Ring", 5, price=90, currency="chaos", force=False)
    assert guard.duplicate


def test_identical_items_at_original_price_are_allowed():
    guard = kb.DuplicateGuard()
    for price in (100, 100, 100, 90):
        guard.prepare(
            2, "Test", f"Unique Ring\nNote: ~price {price} chaos", 5, price=price, currency="chaos", force=False
        )
        assert guard.duplicate == (price == 90)
        if price == 100:
            guard.pasted(90, None, manual=False)


@pytest.mark.parametrize(
    ("binding", "copy_key", "shifted_key"),
    [
        ("f1", Key.f1, Key.f1),
        ("f7", Key.f7, Key.f7),
        ("g", KeyCode.from_char("g"), KeyCode.from_char("G")),
    ],
)
def test_guarded_listener(monkeypatch, binding, copy_key, shifted_key):
    guard = kb.DuplicateGuard()
    monkeypatch.setattr(kb, "_guard", guard)
    manager = MagicMock()
    manager.settings = kb.settings.PoEMSettings(keys={}, logic={}, gui={}, currency={})
    manager.settings.logic.duplicate_protection = True
    manager.settings.keys.copyitem_key = binding
    monkeypatch.setattr(kb.settings, "settings_manager", manager)
    monkeypatch.setattr(kb, "is_poe_game_window", lambda: True)
    listener = MagicMock()
    monkeypatch.setattr(kb, "Listener", listener)
    mouse = MagicMock()
    monkeypatch.setattr(kb, "pydirectinput", mouse)
    monkeypatch.setattr(kb, "pyautogui", mouse)
    clip = MagicMock()
    monkeypatch.setattr(kb, "pyperclip", clip)
    notice = MagicMock()
    kb.KeyboardListenerManager().start(blocking=False, notify=notice)
    press = listener.call_args.kwargs["on_press"]
    release = listener.call_args.kwargs["on_release"]
    item = "Item Class: Rings\nRarity: Unique\nExample\nGold Ring\n--------\nNote: ~price {} chaos"
    clip.paste.side_effect = [item.format(100), "100", item.format(90), item.format(90), "90"]
    release(Key.f2)
    release(Key.f3)
    mouse.hotkey.assert_not_called()
    release(copy_key)
    release(Key.f2)
    release(Key.f2)
    release(Key.f3)
    release(Key.f2)
    release(Key.f3)
    release(copy_key)
    release(Key.f2)
    release(Key.f3)
    assert mouse.rightClick.call_count == 1
    clip.copy.assert_called_once_with("90")
    assert f"Shift+{binding.upper()}" in notice.call_args.args[0]
    press(Key.shift_l)
    release(shifted_key)
    release(Key.shift_l)
    release(Key.f2)
    release(Key.f3)
    release(Key.f3)
    clip.copy.assert_called_with("81")
    assert clip.copy.call_count == 2
