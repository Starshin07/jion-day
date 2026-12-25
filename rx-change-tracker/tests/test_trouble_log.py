"""문제 기록: 문제는 남고, 환자와 직원 정보는 남지 않는다."""

import logging
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from threading import Thread

import pytest

from rx_tracker import trouble_log
from rx_tracker.core.errors import DuplicateTicket

from .conftest import Hospital

ROOT = Path(__file__).parent.parent
log = logging.getLogger("시험")


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    root = logging.getLogger()
    before, level = list(root.handlers), root.level
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr("threading.excepthook", None)
    monkeypatch.setattr(logging, "raiseExceptions", True)
    trouble_log.install(tmp_path / "logs")
    yield tmp_path / "logs"
    trouble_log.on_surprise(None)
    for handler in [h for h in root.handlers if h not in before]:
        root.removeHandler(handler)
        handler.close()
    root.setLevel(level)


def test_patient_and_staff_are_not_written(folder: Path, hospital: Hospital) -> None:
    hospital.request(no="12345678")
    try:
        hospital.request(no="12345678")
    except DuplicateTicket:
        log.exception("등록하지 못함")
    try:
        {"홍길동": 1}["김영희 12345678"]
    except KeyError as error:
        try:
            raise ValueError("홍길동") from error
        except ValueError:
            log.exception("번호 12345678 처리 중")
    text = trouble_log.recent(folder)
    for secret in ("12345678", "김검사", "홍길동", "김영희"):
        assert secret not in text
    assert "DuplicateTicket" in text and "ValueError" in text and "KeyError" in text
    assert "test_trouble_log.py:" in text and "service.py:" in text  # 어디서 났는지는 남는다


def test_computer_messages_are_kept_without_the_account_name(folder: Path) -> None:
    try:
        open(Path.home() / "없는 폴더" / "rx.db")
    except OSError:
        log.exception("열지 못함")
    text = trouble_log.recent(folder)
    assert "No such file" in text and str(Path.home()) not in text


def test_repeated_trouble_is_written_once(folder: Path) -> None:
    for _ in range(1000):
        log.warning("백업하지 못했습니다")
    log.warning("다른 문제")
    text = trouble_log.recent(folder)
    assert text.count("백업하지 못했습니다") == 1 and "다른 문제" in text


def test_unexpected_errors_are_written_and_told(folder: Path) -> None:
    told: list[int] = []
    trouble_log.on_surprise(lambda: told.append(1))

    def broken() -> None:
        raise RuntimeError("홍길동")

    worker = Thread(target=broken)
    worker.start()
    worker.join()
    try:
        broken()
    except RuntimeError as error:
        sys.excepthook(RuntimeError, error, error.__traceback__)
    assert told == [1, 1]
    text = trouble_log.recent(folder)
    assert "RuntimeError" in text and "broken" in text and "홍길동" not in text


def test_hard_crash_leaves_a_trace(tmp_path: Path) -> None:
    code = (
        "import faulthandler, sys; from pathlib import Path; from rx_tracker import trouble_log; "
        "trouble_log.install(Path(sys.argv[1])); faulthandler._sigsegv()"
    )
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], cwd=ROOT, check=False)
    assert "<string>" in trouble_log.recent(tmp_path)


def test_program_starts_even_if_nothing_can_be_written(tmp_path: Path) -> None:
    (tmp_path / "logs").write_text("폴더가 아니라 파일", encoding="utf-8")
    trouble_log.install(tmp_path / "logs")
    assert trouble_log.recent(tmp_path / "logs") == ""
