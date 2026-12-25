"""다른 프로그램을 쓰는 중에도 듣는 단축키. 윈도우에 등록만 하고, 다른 자판 입력은 보지 않는다."""

import logging
import sys
from collections.abc import Callable
from ctypes import wintypes
from typing import Protocol

from PySide6.QtCore import QAbstractNativeEventFilter, QByteArray, QCoreApplication

log = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
_ID = 1
_ALT, _CONTROL, _SHIFT, _NO_REPEAT = 0x1, 0x2, 0x4, 0x4000

# 이름 -> (보이는 이름, 함께 누르는 것, 글쇠)
COMBOS: dict[str, tuple[str, int, int]] = {
    "ctrl+alt+n": ("Ctrl + Alt + N", _CONTROL | _ALT, 0x4E),
    "ctrl+alt+z": ("Ctrl + Alt + Z", _CONTROL | _ALT, 0x5A),
    "ctrl+shift+f9": ("Ctrl + Shift + F9", _CONTROL | _SHIFT, 0x78),
}


class HotkeyApi(Protocol):
    def register(self, modifiers: int, key: int) -> bool: ...

    def unregister(self) -> None: ...


class WindowsApi:
    def __init__(self, number: int = _ID) -> None:
        self._number = number

    def register(self, modifiers: int, key: int) -> bool:
        if sys.platform != "win32":
            return False
        import ctypes

        return bool(ctypes.windll.user32.RegisterHotKey(None, self._number, modifiers | _NO_REPEAT, key))

    def unregister(self) -> None:
        if sys.platform == "win32":
            import ctypes

            ctypes.windll.user32.UnregisterHotKey(None, self._number)


class Hotkey(QAbstractNativeEventFilter):
    def __init__(self, on_press: Callable[[], object], api: HotkeyApi | None = None) -> None:
        super().__init__()
        self._on_press = on_press
        self._api = api or WindowsApi()
        self._active = False

    @property
    def active(self) -> bool:
        return self._active

    def use(self, combo: str) -> bool:
        """빈 글자면 끈다. 다른 프로그램이 이미 쓰는 단축키면 False."""
        self.close()
        if combo not in COMBOS:
            return True
        _, modifiers, key = COMBOS[combo]
        if not self._api.register(modifiers, key):
            return False
        self._active = True
        app = QCoreApplication.instance()
        if app is not None:
            app.installNativeEventFilter(self)
        return True

    def close(self) -> None:
        if self._active:
            self._active = False
            self._api.unregister()
            app = QCoreApplication.instance()
            if app is not None:
                app.removeNativeEventFilter(self)

    def nativeEventFilter(
        self, event_type: QByteArray | bytes | bytearray | memoryview, message: int
    ) -> tuple[bool, int]:
        kind = event_type.data() if isinstance(event_type, QByteArray) else event_type
        if bytes(kind) == b"windows_generic_MSG":
            received = wintypes.MSG.from_address(int(message))
            if received.message == WM_HOTKEY and received.wParam == _ID:
                try:
                    self._on_press()
                except Exception:
                    log.exception("단축키를 처리하지 못했습니다")
                return True, 0
        return False, 0
