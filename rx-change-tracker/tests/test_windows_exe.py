"""만든 exe 를 진짜 윈도우 화면에서 켜 본다. 깃허브의 윈도우에서 RX_EXE 를 주고 부른다."""

import ctypes
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

EXE = os.environ.get("RX_EXE", "")
if sys.platform != "win32" or not EXE:
    pytest.skip("윈도우에서 exe 를 만든 뒤에만 합니다", allow_module_level=True)

user32 = ctypes.windll.user32
TOPMOST = 0x8


def windows() -> dict[int, str]:
    """지금 화면에 보이는 창들."""
    found: dict[int, str] = {}

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def look(handle: int, _: int) -> bool:
        if user32.IsWindowVisible(ctypes.c_void_p(handle)):
            text = ctypes.create_unicode_buffer(200)
            user32.GetWindowTextW(ctypes.c_void_p(handle), text, 200)
            found[handle] = text.value
        return True

    user32.EnumWindows(look, None)
    return found


def wait_for(what: str, ready: Callable[[], object], seconds: float = 40) -> None:
    end = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < end, f"{what}: 보이는 창 {sorted(set(windows().values()))}"
        time.sleep(0.2)


def titled(title: str) -> list[int]:
    return [handle for handle, text in windows().items() if text == title]


def press(*keys: int) -> None:
    for key in keys:
        user32.keybd_event(key, 0, 0, 0)
    for key in reversed(keys):
        user32.keybd_event(key, 0, 2, 0)


def photograph(name: str) -> None:
    folder = os.environ.get("RX_SHOTS")
    if folder:
        code = (
            "import sys; from PySide6.QtGui import QGuiApplication as A; a = A([]); "
            "a.primaryScreen().grabWindow(0).save(sys.argv[1])"
        )
        env = {**os.environ, "QT_QPA_PLATFORM": "windows"}
        subprocess.run([sys.executable, "-c", code, f"{folder}/{name}.png"], env=env, check=True)


class Pc:
    def __init__(self, data: Path) -> None:
        self.data = data
        self.running: list[subprocess.Popen[bytes]] = []

    def turn_on(self) -> None:
        self.running.append(subprocess.Popen([EXE, "--data", str(self.data)]))

    def pull_the_plug(self) -> None:
        for process in self.running:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
        self.running.clear()
        wait_for("꺼지기", lambda: not titled("처방변경 추적"))


@pytest.fixture
def pc(tmp_path: Path) -> Iterator[Pc]:
    settings = {"station_id": "pc", "role": "EXAMINER", "user": "연습", "hotkey": "ctrl+alt+n"}
    (tmp_path / "this-pc.json").write_text(json.dumps(settings), encoding="utf-8")
    pc = Pc(tmp_path)
    yield pc
    pc.pull_the_plug()


def test_exe_on_a_real_screen(pc: Pc) -> None:
    pc.turn_on()
    wait_for("미니 창", lambda: titled("처방변경 추적"))
    (mini,) = titled("처방변경 추적")
    assert user32.GetWindowLongW(ctypes.c_void_p(mini), -20) & TOPMOST  # 항상 위

    time.sleep(2)
    press(0x11, 0x12, 0x4E)  # 다른 프로그램을 보는 중에 Ctrl+Alt+N
    wait_for("단축키로 새 요청", lambda: titled("새 요청"), 10)
    time.sleep(1)
    photograph("exe")

    pc.turn_on()  # 두 번 켜면 이미 켜져 있다고만 한다
    wait_for("두 번째는 안내만", lambda: len(titled("처방변경 추적")) == 2)
    pc.pull_the_plug()

    pc.turn_on()  # 전원이 나간 뒤 다시 켜기
    wait_for("다시 켜기", lambda: titled("처방변경 추적"))
    log = (pc.data / "logs" / "trouble.log").read_text(encoding="utf-8")
    assert log.count("켜짐:") >= 2 and "CRITICAL" not in log


def test_checkup_report(tmp_path: Path) -> None:
    result = tmp_path / "점검.txt"
    subprocess.run([EXE, "--data", str(tmp_path / "data"), "--check", str(result)], check=True, timeout=60)
    text = result.read_text(encoding="utf-8")
    print(text)
    for name in ("윈도우", "저장 폴더", "백업", "화면", "글꼴", "단축키"):
        assert f"[됨] {name}:" in text, text
