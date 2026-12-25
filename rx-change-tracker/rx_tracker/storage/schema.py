"""SQLite 표 구조. 시각은 모두 시간대가 포함된 ISO 8601 글자로 저장한다."""

from collections.abc import Iterable

from ..core.fsm import CLOSED, Status
from ..core.model import AlertKind, ChangeKind, EntryKind, Eye, PatientState

SCHEMA_VERSION = 1


def _values(items: Iterable[str]) -> str:
    return ", ".join(f"'{item}'" for item in sorted(items))


SCHEMA_SQL = f"""
CREATE TABLE ticket (
    id                TEXT PRIMARY KEY,
    patient_no        TEXT NOT NULL CHECK (patient_no <> ''),
    patient_name      TEXT NOT NULL,
    exam_name         TEXT NOT NULL CHECK (exam_name <> ''),
    change_kind       TEXT NOT NULL CHECK (change_kind IN ({_values(ChangeKind)})),
    eye_before        TEXT CHECK (eye_before IN ({_values(Eye)})),
    eye_after         TEXT CHECK (eye_after IN ({_values(Eye)})),
    detail            TEXT NOT NULL DEFAULT '',
    reason            TEXT NOT NULL,
    owner             TEXT NOT NULL,
    status            TEXT NOT NULL CHECK (status IN ({_values(Status)})),
    status_since      TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    message_copied_at TEXT,
    result_sent_at    TEXT,
    patient_state     TEXT NOT NULL CHECK (patient_state IN ({_values(PatientState)})),
    closed_at         TEXT,
    CHECK (change_kind <> 'EYE' OR (
        eye_before IS NOT NULL AND eye_after IS NOT NULL AND eye_before <> eye_after)),
    CHECK (change_kind NOT IN ('EXAM', 'OTHER') OR detail <> ''),
    CHECK ((closed_at IS NOT NULL) = (status IN ({_values(CLOSED)})))
);

-- 같은 환자, 같은 검사는 진행 중인 건이 하나만 있을 수 있다
CREATE UNIQUE INDEX ticket_one_open ON ticket (patient_no, exam_name)
    WHERE status NOT IN ({_values(CLOSED)});

CREATE TABLE history (
    id           INTEGER PRIMARY KEY,
    ticket_id    TEXT NOT NULL REFERENCES ticket (id) ON DELETE CASCADE,
    at           TEXT NOT NULL,
    actor        TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ({_values(EntryKind)})),
    trigger_name TEXT,
    from_status  TEXT,
    to_status    TEXT,
    note         TEXT NOT NULL DEFAULT '',
    source       TEXT NOT NULL DEFAULT 'manual'
);
CREATE INDEX history_by_ticket ON history (ticket_id, id);

CREATE TABLE alert (
    ticket_id    TEXT NOT NULL REFERENCES ticket (id) ON DELETE CASCADE,
    kind         TEXT NOT NULL CHECK (kind IN ({_values(AlertKind)})),
    status_since TEXT NOT NULL,
    sequence     INTEGER NOT NULL,
    fired_at     TEXT NOT NULL,
    acked_at     TEXT,
    PRIMARY KEY (ticket_id, kind, status_since, sequence)
);

PRAGMA user_version = {SCHEMA_VERSION};
"""
