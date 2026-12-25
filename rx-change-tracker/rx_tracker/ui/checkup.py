"""PC 점검. 이 PC 에서 프로그램이 제대로 돌 수 있는지 한 번에 살펴본다."""

import ctypes
import platform
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtGui import QFontInfo, QGuiApplication
from PySide6.QtWidgets import QApplication, QGridLayout, QPlainTextEdit, QSystemTrayIcon

from .. import __version__, trouble_log
from ..storage.sqlite_repository import BACKUP_PATTERN
from .dialogs import Dialog
from .hotkey import COMBOS, HotkeyApi, WindowsApi
from .theme import Theme
from .widgets import label

SMALLEST_WIDTH = 980  # 큰 창이 들어가는 폭
ENOUGH_BYTES = 500 * 1024**2


@dataclass(frozen=True, slots=True)
class Finding:
    name: str
    ok: bool
    detail: str


def examine(data_dir: Path, hotkey: str = "", keys: HotkeyApi | None = None) -> list[Finding]:
    """hotkey 는 이 프로그램이 지금 쓰고 있는 단축키."""
    return [
        _windows(),
        _folder(data_dir),
        _backup(data_dir),
        _screen(),
        _font(),
        _sound(),
        _notice(),
        _hotkeys(hotkey, keys or WindowsApi(number=2)),
    ]


def _windows() -> Finding:
    right = sys.platform == "win32" and sys.getwindowsversion().major >= 10
    return Finding("윈도우", right, f"{platform.system()} {platform.version()}")


def _folder(data_dir: Path) -> Finding:
    trial = data_dir / "checkup.tmp"
    try:
        trial.write_text("ok", encoding="utf-8")
        trial.unlink()
        free = shutil.disk_usage(data_dir).free
    except OSError as error:
        return Finding("저장 폴더", False, f"쓸 수 없습니다: {trouble_log.private(str(error))}")
    place = trouble_log.private(str(data_dir))
    return Finding("저장 폴더", free >= ENOUGH_BYTES, f"{place}, 빈 곳 {free / 1024**3:.1f}GB")


def _backup(data_dir: Path) -> Finding:
    times = [path.stat().st_mtime for path in (data_dir / "backups").glob(BACKUP_PATTERN)]
    if not times:
        return Finding("백업", False, "아직 없습니다. 켠 뒤 몇 초 지나서 다시 점검해 주세요.")
    last = datetime.fromtimestamp(max(times))
    fresh = (datetime.now() - last).total_seconds() < 2 * 3600
    return Finding("백업", fresh, f"마지막 {last:%m월 %d일 %H:%M}, 모두 {len(times)}개")


def _screen() -> Finding:
    sizes = [
        (screen.availableGeometry().width(), screen.availableGeometry().height(), screen.devicePixelRatio())
        for screen in QGuiApplication.screens()
    ]
    detail = ", ".join(f"{w}x{h} (배율 {scale:.0%})" for w, h, scale in sizes)
    return Finding("화면", max((w for w, _, _ in sizes), default=0) >= SMALLEST_WIDTH, detail)


def _font() -> Finding:
    family = QFontInfo(QApplication.font()).family()
    return Finding("글꼴", family.startswith("Pretendard"), family)


def _sound() -> Finding:
    if sys.platform != "win32":
        return Finding("소리", False, "윈도우에서만 납니다")
    devices = ctypes.windll.winmm.waveOutGetNumDevs()
    return Finding("소리", devices > 0, "소리 장치 있음" if devices else "소리 장치를 찾을 수 없습니다")


def _notice() -> Finding:
    right = QSystemTrayIcon.isSystemTrayAvailable() and QSystemTrayIcon.supportsMessages()
    return Finding("윈도우 알림", right, "쓸 수 있음" if right else "작업 표시줄 아이콘을 쓸 수 없습니다")


def _hotkeys(held: str, keys: HotkeyApi) -> Finding:
    usable = []
    for combo, (name, modifiers, key) in COMBOS.items():
        if combo == held:
            usable.append(f"{name} (지금 쓰는 중)")
        elif keys.register(modifiers, key):
            keys.unregister()
            usable.append(name)
    return Finding("단축키", bool(usable), ", ".join(usable) or "쓸 수 있는 것이 없습니다")


def report(findings: list[Finding], log_dir: Path) -> str:
    """그대로 보내도 되는 글. 환자 정보가 들어가지 않는다."""
    lines = [f"처방변경 추적 {__version__} PC 점검 {datetime.now():%Y-%m-%d %H:%M}", ""]
    lines += [f"[{'됨' if f.ok else '확인'}] {f.name}: {f.detail}" for f in findings]
    return "\n".join([*lines, "", "문제 기록", trouble_log.recent(log_dir) or "없음"])


class CheckupDialog(Dialog):
    def __init__(self, look: Callable[[], list[Finding]], log_dir: Path, theme: Theme) -> None:
        super().__init__("PC 점검", "점검 결과 복사", theme, width=640)
        findings = look()
        self.text = report(findings, log_dir)
        wrong = sum(not finding.ok for finding in findings)
        self.body.addWidget(
            label(f"확인할 것이 {wrong}가지 있습니다" if wrong else "모두 정상입니다", "heading")
        )
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(2, 1)
        for row, finding in enumerate(findings):
            grid.addWidget(label("됨", "muted") if finding.ok else label("확인", "problem"), row, 0)
            grid.addWidget(label(finding.name, "section"), row, 1)
            grid.addWidget(label(finding.detail, wrap=True), row, 2)
        self.body.addLayout(grid)
        self.body.addWidget(label(f"문제 기록 (버전 {__version__})", "section"))
        self.log = QPlainTextEdit(trouble_log.recent(log_dir) or "없음")
        self.log.setReadOnly(True)
        self.log.setFixedHeight(round(150 * theme.scale))
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
        self.body.addWidget(self.log)
        self.body.addWidget(
            label("환자 이름과 등록번호는 기록에 남지 않습니다. 문제가 있으면 이 창을 사진으로 찍거나 복사해 주세요.", "hint", True)
        )
        self.dismiss.setFocus()
