"""설계 점검: 상태 이동 표에 막다른 길이 없는지, 저장 구조가 잘못된 자료를 막는지 확인한다."""

import ast
import sqlite3
from pathlib import Path

import pytest

from rx_tracker.core.fsm import CLOSED, STATUS_LABEL, TRANSITIONS, TRIGGER_LABEL, Status, Trigger
from rx_tracker.core.settings import Settings
from rx_tracker.storage.schema import SCHEMA_SQL

PACKAGE = Path(__file__).parent.parent / "rx_tracker"


def reachable(start: Status) -> set[Status]:
    seen, todo = {start}, [start]
    while todo:
        here = todo.pop()
        for step in TRANSITIONS:
            if step.source == here and step.target not in seen:
                seen.add(step.target)
                todo.append(step.target)
    return seen


def test_every_status_is_reachable_from_start() -> None:
    assert reachable(Status.REQUESTED) == set(Status)


def test_every_open_status_can_finish_and_be_canceled() -> None:
    for status in set(Status) - CLOSED:
        assert CLOSED <= reachable(status), status
        assert any(t.source == status and t.trigger == Trigger.CANCEL for t in TRANSITIONS), status


def test_closed_status_has_no_exit() -> None:
    assert not [t for t in TRANSITIONS if t.source in CLOSED]


def test_same_button_never_leads_to_two_places() -> None:
    keys = [(t.source, t.trigger) for t in TRANSITIONS]
    assert len(keys) == len(set(keys))


def test_result_cannot_be_sent_before_prescription_changed() -> None:
    assert {t.source for t in TRANSITIONS if t.target == Status.SENT} == {Status.RX_CHANGED}


def test_labels_and_time_limits_cover_everything() -> None:
    assert set(STATUS_LABEL) == set(Status)
    assert set(TRIGGER_LABEL) == set(Trigger)
    assert set(Settings().overdue_after) == set(Status) - CLOSED


@pytest.mark.parametrize("path", sorted((PACKAGE / "core").glob("*.py")), ids=lambda p: p.name)
def test_core_does_not_know_outer_layers(path: Path) -> None:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            assert node.level <= 1, f"{path.name}: core 밖을 import"
            assert not (node.module or "").startswith("rx_tracker")
        elif isinstance(node, ast.Import):
            assert not [a.name for a in node.names if a.name.startswith("rx_tracker")]


@pytest.fixture
def db() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.executescript(SCHEMA_SQL)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def insert(db: sqlite3.Connection, **changes: object) -> None:
    row: dict[str, object] = {
        "id": "a", "patient_no": "00000001", "patient_key": "00000001", "patient_name": "연습환자",
        "exam_name": "SPECTRALIS OCT", "exam_key": "oct", "detail": "", "memo": "", "status_note": "", "version": 1,
        "change_kind": "EYE", "eye_before": "OU",
        "eye_after": "OD", "reason": "좌안 촬영 불가", "owner": "검사자1",
        "status": "REQUESTED", "status_since": "2026-01-02T09:00:00+09:00",
        "created_at": "2026-01-02T09:00:00+09:00", "patient_state": "WAITING",
    } | changes
    marks = ", ".join("?" for _ in row)
    db.execute(f"INSERT INTO ticket ({', '.join(row)}) VALUES ({marks})", list(row.values()))


def test_valid_ticket_is_accepted(db: sqlite3.Connection) -> None:
    insert(db)


@pytest.mark.parametrize(
    "bad",
    [
        {"eye_after": None},
        {"eye_after": "OU"},
        {"patient_no": ""},
        {"change_kind": "OTHER", "detail": ""},
        {"status": "DELAYED"},
        {"status": "SENT"},
    ],
    ids=["눈 미지정", "바뀐 것 없음", "등록번호 없음", "내용 없음", "없는 상태", "끝난 시각 없음"],
)
def test_bad_ticket_is_refused(db: sqlite3.Connection, bad: dict[str, object]) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        insert(db, **bad)


def test_same_patient_same_exam_only_one_open(db: sqlite3.Connection) -> None:
    insert(db)
    with pytest.raises(sqlite3.IntegrityError):
        insert(db, id="b", status="REJECTED")
    insert(db, id="c", exam_key="안저촬영")
    insert(db, id="d", status="SENT", closed_at="2026-01-02T09:30:00+09:00")


def test_same_alert_is_stored_once_and_goes_with_ticket(db: sqlite3.Connection) -> None:
    insert(db)
    alert = ("a", "OVERDUE", "OWNER", "2026-01-02T09:00:00+09:00", 0, "2026-01-02T09:05:00+09:00")
    sql = (
        "INSERT INTO alert (ticket_id, kind, audience, status_since, sequence, fired_at) "
        "VALUES (?,?,?,?,?,?)"
    )
    db.execute(sql, alert)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(sql, alert)
    db.execute("DELETE FROM ticket")
    assert db.execute("SELECT count(*) FROM alert").fetchone() == (0,)
