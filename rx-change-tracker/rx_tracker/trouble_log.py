"""문제 기록. 고칠 때 필요한 것만 남기고, 환자와 직원 정보는 남기지 않는다.

오류에 딸린 글에는 이름이나 번호가 섞일 수 있다. 그래서 컴퓨터가 만든 글(디스크 오류 등)만 남기고
나머지는 오류의 종류와 난 자리만 적는다.
"""

import faulthandler
import logging
import platform
import re
import sqlite3
import sys
import threading
import traceback
from collections import deque
from collections.abc import Callable
from datetime import timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

from . import __version__

log = logging.getLogger(__name__)

FILE_NAME = "trouble.log"
CRASH_NAME = "crash.log"
_REPEAT = timedelta(minutes=10).total_seconds()
_ABOUT_COMPUTER = (OSError, sqlite3.Error, ImportError, AttributeError, NameError, MemoryError)

_on_surprise: Callable[[], None] | None = None


def install(folder: Path) -> None:
    """이 뒤로 생기는 문제를 모두 folder 에 적는다. 적지 못해도 프로그램은 켜진다."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            folder / FILE_NAME, maxBytes=500_000, backupCount=2, encoding="utf-8"
        )
        # 프로그램째 꺼지는 문제는 파이썬이 적을 수 없어 따로 받는다. 파일은 끝까지 열어 둔다
        faulthandler.enable(open(folder / CRASH_NAME, "a", encoding="utf-8"))  # noqa: SIM115
    except OSError:
        return
    handler.setFormatter(PrivateFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(_SkipRepeats())
    logging.raiseExceptions = False  # 디스크가 가득 차 못 적는 일로 또 오류를 내지 않는다
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    sys.excepthook = _surprise
    threading.excepthook = lambda args: _surprise(
        args.exc_type, args.exc_value or args.exc_type(), args.exc_traceback
    )
    log.info("켜짐: %s, %s", __version__, platform.platform())


def on_surprise(tell: Callable[[], None] | None) -> None:
    """미리 생각하지 못한 오류가 났을 때 화면에 알릴 방법."""
    global _on_surprise
    _on_surprise = tell


def _surprise(
    kind: type[BaseException], error: BaseException, trace: TracebackType | None
) -> None:
    if issubclass(kind, KeyboardInterrupt):
        return
    log.critical("예상하지 못한 문제", exc_info=(kind, error, trace))
    if _on_surprise is not None:
        try:
            _on_surprise()
        except Exception:
            log.exception("문제가 생긴 것을 화면에 알리지 못했습니다")


def recent(folder: Path, lines: int = 200) -> str:
    found: deque[str] = deque(maxlen=lines)
    for name in (CRASH_NAME, FILE_NAME):
        try:
            with open(folder / name, encoding="utf-8", errors="replace") as file:
                found.extend(file)
        except OSError:
            continue
    return "".join(found)


def private(text: str) -> str:
    """등록번호처럼 긴 숫자와, 윈도우 계정 이름이 든 폴더를 가린다."""
    return re.sub(r"\d{7,}", "(숫자)", text.replace(str(Path.home()), "~"))


class PrivateFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        record.exc_text = None  # 다른 곳에서 만들어 둔 글을 그대로 쓰지 않는다
        return private(super().format(record))

    def formatException(
        self, ei: tuple[type[BaseException], BaseException, TracebackType | None] | tuple[None, None, None]
    ) -> str:
        lines: list[str] = []
        error = ei[1]
        while error is not None:
            about = f": {error}" if isinstance(error, _ABOUT_COMPUTER) else ""
            lines.append(f"  {type(error).__name__}{about}")
            lines += [
                f"    {Path(frame.filename).name}:{frame.lineno} {frame.name}"
                for frame in traceback.extract_tb(error.__traceback__)
            ]
            error = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
        return "\n".join(lines)


class _SkipRepeats(logging.Filter):
    """1초마다 같은 문제가 나도 처음 난 기록이 밀려 사라지지 않게 10분에 한 번만 적는다."""

    def __init__(self) -> None:
        super().__init__()
        self._last: dict[tuple[object, ...], float] = {}

    def filter(self, record: logging.LogRecord) -> bool:
        kind = record.exc_info[0] if record.exc_info else None
        key = (record.name, record.getMessage(), kind)
        last = self._last.get(key)
        if last is not None and record.created - last < _REPEAT:
            return False
        self._last[key] = record.created
        return True
