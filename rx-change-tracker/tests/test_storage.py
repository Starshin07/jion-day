"""꺼짐, 망가짐, 동시에 누름. 자료를 잃지 않는지 확인한다."""

import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Barrier

import pytest

from rx_tracker.core.errors import DuplicateTicket, StaleTicket, StorageError
from rx_tracker.core.events import MaintenanceFailed
from rx_tracker.core.fsm import Trigger
from rx_tracker.core.model import CatalogKind
from rx_tracker.core.roles import Role, Station
from rx_tracker.core.settings import SharedSettings
from rx_tracker.engine import open_engine

from .conftest import DESK, KIM, OCT_RIGHT, Hospital

ROOT = Path(__file__).parent.parent


def room(n: int) -> Station:
    return Station(f"room-{n}", f"{n}번", Role.EXAMINER, f"검사자{n}")


def test_thirty_pcs_press_the_same_button(hospital: Hospital) -> None:
    t = hospital.request()
    start = Barrier(30)

    def press(n: int) -> str:
        start.wait()
        try:
            hospital.tickets.move(room(n), t.id, t.version, Trigger.CONFIRM_RX)
            return "성공"
        except StaleTicket:
            return "늦음"

    with ThreadPoolExecutor(30) as pool:
        results = list(pool.map(press, range(30)))
    assert (results.count("성공"), results.count("늦음")) == (1, 29)
    assert len(hospital.tickets.history(t.id)) == 2


def test_thirty_pcs_register_at_once(hospital: Hospital) -> None:
    start = Barrier(30)

    def register(n: int) -> list[str]:
        start.wait()
        results = []
        for no in ("99999999", f"{n:08d}"):
            try:
                hospital.tickets.create(room(n), no, "", OCT_RIGHT)
                results.append("성공")
            except DuplicateTicket:
                results.append("중복")
        return results

    with ThreadPoolExecutor(30) as pool:
        results = list(pool.map(register, range(30)))
    assert [r[0] for r in results].count("성공") == 1
    assert all(r[1] == "성공" for r in results)
    assert len(hospital.engine.repository.list_open()) == 31


def test_nothing_is_half_saved(hospital: Hospital, monkeypatch: pytest.MonkeyPatch) -> None:
    t = hospital.request()
    revision = hospital.engine.repository.revision()

    def fail(_: object) -> None:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(hospital.engine.repository, "add_history", fail)
    with pytest.raises(StorageError, match="저장하지 못했습니다"):
        hospital.tickets.move(DESK, t.id, t.version, Trigger.NOTIFY_NURSE)
    monkeypatch.undo()
    assert hospital.engine.repository.get(t.id) == t
    assert hospital.engine.repository.revision() == revision
    hospital.tickets.move(DESK, t.id, t.version, Trigger.NOTIFY_NURSE)


WRITER = """
import sys
from pathlib import Path
from rx_tracker.engine import open_engine
from tests.conftest import KIM, OCT_RIGHT
engine = open_engine(Path(sys.argv[1]))
for n in range(100000):
    engine.tickets.create(KIM, f"{n:08d}", "", OCT_RIGHT)
    print(f"{n:08d}", flush=True)
"""


def test_killed_program_keeps_every_confirmed_click(tmp_path: Path) -> None:
    writer = subprocess.Popen(
        [sys.executable, "-c", WRITER, str(tmp_path)], cwd=ROOT, stdout=subprocess.PIPE, text=True
    )
    assert writer.stdout is not None
    confirmed = [writer.stdout.readline() for _ in range(50)]
    writer.kill()
    confirmed += writer.stdout.readlines()
    writer.wait()
    numbers = {line.strip() for line in confirmed if line.endswith("\n")}
    engine = open_engine(tmp_path)
    try:
        assert engine.recovery is None
        saved = {t.patient_no for t in engine.repository.list_open()}
        assert len(numbers) >= 50
        assert numbers <= saved
    finally:
        engine.close()


@pytest.mark.parametrize("how", ["엉뚱한 내용", "0바이트", "가운데 손상"])
def test_damaged_file_is_restored_from_backup(
    open_hospital: Callable[..., Hospital], tmp_path: Path, how: str
) -> None:
    hospital = open_hospital()
    kept = [hospital.request(no=f"{n:08d}") for n in range(40)]
    hospital.tickets.tick()  # 백업
    hospital.engine.close()

    path = tmp_path / "rx.db"
    data = bytearray(path.read_bytes())
    if how == "엉뚱한 내용":
        data[:] = b"not a database" * 100
    elif how == "0바이트":
        data.clear()
    else:
        data[4096 : len(data) - 4096] = b"\xff" * (len(data) - 8192)
    path.write_bytes(data)

    after = open_hospital()
    recovery = after.engine.recovery
    assert recovery is not None and recovery.restored_from is not None
    assert recovery.damaged_file.read_bytes() == bytes(data)
    assert after.engine.repository.list_open() == kept


def test_locked_or_newer_file_is_not_treated_as_damaged(tmp_path: Path) -> None:
    open_engine(tmp_path).close()
    db = sqlite3.connect(tmp_path / "rx.db")
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(StorageError, match="새 버전"):
        open_engine(tmp_path)
    assert not list(tmp_path.glob("*damaged*"))


def test_old_records_and_backups_are_removed_but_open_ones_stay(
    hospital: Hospital, tmp_path: Path
) -> None:
    still_open = hospital.request(no="00000001")
    done = hospital.request(no="77654321")
    hospital.tickets.move(KIM, done.id, done.version, Trigger.CANCEL, "환자 귀가")
    hospital.tickets.tick()
    hospital.wait(days=6, hours=23)
    assert hospital.engine.repository.get(done.id) is not None
    hospital.wait(hours=2)
    assert hospital.engine.repository.get(done.id) is None
    assert hospital.engine.repository.get(still_open.id) == still_open
    assert hospital.tickets.history(done.id) == []

    hospital.wait(days=7, hours=1)
    hospital.engine.close()
    leftovers = [p for p in tmp_path.rglob("*") if p.is_file() and b"77654321" in p.read_bytes()]
    assert leftovers == []


def test_backup_failure_does_not_stop_the_program(hospital: Hospital, tmp_path: Path) -> None:
    failures: list[MaintenanceFailed] = []
    hospital.engine.bus.subscribe(MaintenanceFailed, failures.append)
    (tmp_path / "backups").write_text("폴더 자리에 파일이 있음")
    hospital.request()
    hospital.wait(KIM, minutes=5)
    assert len(failures) == 1
    assert hospital.ringing(KIM)


def test_thirty_pcs_polling_is_fast_enough(hospital: Hospital) -> None:
    for n in range(100):
        hospital.request(no=f"{n:08d}")
    hospital.wait(minutes=5)
    began = time.perf_counter()
    for n in range(30):
        hospital.tickets.snapshot(room(n))
    hospital.tickets.tick()
    assert timedelta(seconds=time.perf_counter() - began) < timedelta(seconds=2)


def test_file_from_the_previous_version_is_upgraded(
    open_hospital: Callable[..., Hospital], tmp_path: Path
) -> None:
    hospital = open_hospital()
    ticket = hospital.request()
    hospital.engine.close()
    db = sqlite3.connect(tmp_path / "rx.db")
    db.executescript(
        "DROP TABLE setting; PRAGMA user_version = 1; UPDATE catalog SET hidden = 1 WHERE name = '취소';"
    )
    db.close()

    after = open_hospital()
    assert after.engine.recovery is None
    assert after.engine.repository.list_open() == [ticket]
    cards = after.catalog.items(CatalogKind.PHRASE, include_hidden=True)
    assert len(cards) == 7 and "취소" not in {card.name for card in cards}
    after.tickets.change_settings(DESK, SharedSettings(keep_days=3))
    assert open_hospital().tickets.settings.keep_closed_for.days == 3
