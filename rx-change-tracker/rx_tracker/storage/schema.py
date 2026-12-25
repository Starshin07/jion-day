"""SQLite 표 구조. 시각은 모두 세계표준시(UTC) ISO 8601 글자로 저장해 글자 순서가 시간 순서와 같다."""

from collections.abc import Iterable

from ..core.fsm import CLOSED, Status
from ..core.model import AlertKind, Audience, CatalogKind, ChangeKind, EntryKind, Eye, PatientState

SCHEMA_VERSION = 2


def _values(items: Iterable[str]) -> str:
    return ", ".join(f"'{item}'" for item in sorted(items))


_SETTING_TABLE = "CREATE TABLE setting (name TEXT PRIMARY KEY, value TEXT NOT NULL);"

# 예전 저장 파일을 한 단계씩 올린다. 열쇠는 올리기 전 버전
MIGRATIONS = {
    # 문구 카드는 이제 숨기지 않고 지우므로, 숨겨 둔 것은 지운다
    1: f"{_SETTING_TABLE} DELETE FROM catalog WHERE kind = 'PHRASE' AND hidden = 1;",
}

SCHEMA_SQL = f"""
CREATE TABLE ticket (
    id                TEXT PRIMARY KEY,
    patient_no        TEXT NOT NULL CHECK (patient_no <> ''),
    patient_key       TEXT NOT NULL,
    patient_name      TEXT NOT NULL,
    exam_name         TEXT NOT NULL CHECK (exam_name <> ''),
    exam_key          TEXT NOT NULL,
    change_kind       TEXT NOT NULL CHECK (change_kind IN ({_values(ChangeKind)})),
    eye_before        TEXT CHECK (eye_before IN ({_values(Eye)})),
    eye_after         TEXT CHECK (eye_after IN ({_values(Eye)})),
    detail            TEXT NOT NULL,
    reason            TEXT NOT NULL CHECK (reason <> ''),
    owner             TEXT NOT NULL CHECK (owner <> ''),
    status            TEXT NOT NULL CHECK (status IN ({_values(Status)})),
    status_since      TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    message_copied_at TEXT,
    result_sent_at    TEXT,
    patient_state     TEXT NOT NULL CHECK (patient_state IN ({_values(PatientState)})),
    status_note       TEXT NOT NULL,
    memo              TEXT NOT NULL,
    closed_at         TEXT,
    version           INTEGER NOT NULL,
    CHECK (change_kind <> 'EYE' OR (
        eye_before IS NOT NULL AND eye_after IS NOT NULL AND eye_before <> eye_after)),
    CHECK (change_kind NOT IN ('EXAM', 'OTHER') OR detail <> ''),
    CHECK ((closed_at IS NOT NULL) = (status IN ({_values(CLOSED)})))
);

-- 같은 환자, 같은 검사는 진행 중인 건이 하나만 있을 수 있다
CREATE UNIQUE INDEX ticket_one_open ON ticket (patient_key, exam_key)
    WHERE status NOT IN ({_values(CLOSED)});

CREATE TABLE history (
    id           INTEGER PRIMARY KEY,
    ticket_id    TEXT NOT NULL REFERENCES ticket (id) ON DELETE CASCADE,
    at           TEXT NOT NULL,
    actor        TEXT NOT NULL,
    station      TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ({_values(EntryKind)})),
    trigger_name TEXT,
    from_status  TEXT,
    to_status    TEXT,
    note         TEXT NOT NULL,
    source       TEXT NOT NULL,
    before_json  TEXT
);
CREATE INDEX history_by_ticket ON history (ticket_id, id);

CREATE TABLE alert (
    ticket_id    TEXT NOT NULL REFERENCES ticket (id) ON DELETE CASCADE,
    kind         TEXT NOT NULL CHECK (kind IN ({_values(AlertKind)})),
    audience     TEXT NOT NULL CHECK (audience IN ({_values(Audience)})),
    status_since TEXT NOT NULL,
    sequence     INTEGER NOT NULL,
    fired_at     TEXT NOT NULL,
    acked_at     TEXT,
    PRIMARY KEY (ticket_id, kind, audience, status_since, sequence)
);

CREATE TABLE catalog (
    id        INTEGER PRIMARY KEY,
    kind      TEXT NOT NULL CHECK (kind IN ({_values(CatalogKind)})),
    parent_id INTEGER REFERENCES catalog (id),
    name      TEXT NOT NULL CHECK (name <> ''),
    position  INTEGER NOT NULL,
    hidden    INTEGER NOT NULL CHECK (hidden IN (0, 1)),
    CHECK ((kind = 'REASON') = (parent_id IS NOT NULL))
);

{_SETTING_TABLE}

CREATE TABLE revision (value INTEGER NOT NULL);
INSERT INTO revision VALUES (0);

PRAGMA user_version = {SCHEMA_VERSION};
"""
