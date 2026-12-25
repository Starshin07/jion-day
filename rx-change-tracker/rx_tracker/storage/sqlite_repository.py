"""SQLite 저장소. 단추를 한 번 누를 때마다 디스크에 기록을 마친 뒤 돌아온다."""

import json
import os
import sqlite3
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Any

from ..core.errors import StorageError
from ..core.fsm import CLOSED, Status, Trigger
from ..core.model import (
    Alert,
    AlertKind,
    Audience,
    CatalogItem,
    CatalogKind,
    ChangeKind,
    EntryKind,
    Eye,
    HistoryEntry,
    PatientState,
    RxChange,
    Ticket,
)
from ..core.text import match_key
from .schema import MIGRATIONS, SCHEMA_SQL, SCHEMA_VERSION

BACKUP_PATTERN = "rx-*.db"

_CLOSED_SQL = ", ".join(f"'{status}'" for status in sorted(CLOSED))


class SqliteRepository:
    def __init__(self, path: Path, backup_dir: Path) -> None:
        self._path = path
        self._backup_dir = backup_dir
        self._lock = RLock()
        self._in_transaction = False
        self._changed = False
        try:
            self._db = sqlite3.connect(
                path, isolation_level=None, check_same_thread=False, timeout=5
            )
            self._db.row_factory = sqlite3.Row
            # FULL: 정전이 나도 이미 누른 것은 남는다. secure_delete: 지운 환자 정보를 0으로 덮는다
            for pragma in (
                "journal_mode = WAL",
                "synchronous = FULL",
                "foreign_keys = ON",
                "secure_delete = ON",
            ):
                self._db.execute(f"PRAGMA {pragma}")
            self._prepare_schema()
        except sqlite3.Error as error:
            raise StorageError(f"저장 파일을 열 수 없습니다: {error}") from error

    def _prepare_schema(self) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            self._db.executescript(f"BEGIN IMMEDIATE; {SCHEMA_SQL} COMMIT;")
        elif version > SCHEMA_VERSION:
            self._db.close()
            raise StorageError(
                "저장 파일이 이 프로그램보다 새 버전에서 만들어졌습니다. 프로그램을 새 버전으로 바꿔 주세요."
            )
        for old in range(version or SCHEMA_VERSION, SCHEMA_VERSION):
            self._db.executescript(
                f"BEGIN IMMEDIATE; {MIGRATIONS[old]} PRAGMA user_version = {old + 1}; COMMIT;"
            )

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # --- 트랜잭션 ------------------------------------------------------------

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock:
            if self._in_transaction:
                raise RuntimeError("트랜잭션 안에서 다시 열 수 없습니다")
            try:
                self._db.execute("BEGIN IMMEDIATE")
                self._in_transaction, self._changed = True, False
                yield
                if self._changed:
                    self._db.execute("UPDATE revision SET value = value + 1")
                self._db.execute("COMMIT")
            except BaseException as error:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                if isinstance(error, sqlite3.Error):
                    raise StorageError(f"저장하지 못했습니다: {error}") from error
                raise
            finally:
                self._in_transaction = False

    def _write(self, sql: str, values: Collection[Any] = ()) -> sqlite3.Cursor:
        if not self._in_transaction:
            raise RuntimeError("쓰기는 transaction() 안에서만 할 수 있습니다")
        cursor = self._db.execute(sql, tuple(values))
        self._changed = self._changed or cursor.rowcount > 0
        return cursor

    def _read(self, sql: str, values: Collection[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            try:
                return self._db.execute(sql, tuple(values)).fetchall()
            except sqlite3.Error as error:
                raise StorageError(f"저장 파일을 읽지 못했습니다: {error}") from error

    def revision(self) -> int:
        return int(self._read("SELECT value FROM revision")[0][0])

    # --- 티켓 ----------------------------------------------------------------

    def add_ticket(self, ticket: Ticket) -> None:
        row = _ticket_row(ticket)
        marks = ", ".join("?" for _ in row)
        self._write(f"INSERT INTO ticket ({', '.join(row)}) VALUES ({marks})", row.values())

    def update_ticket(self, ticket: Ticket) -> None:
        row = _ticket_row(ticket)
        sets = ", ".join(f"{column} = ?" for column in row)
        self._write(f"UPDATE ticket SET {sets} WHERE id = ?", [*row.values(), ticket.id])

    def get(self, ticket_id: str) -> Ticket | None:
        rows = self._read("SELECT * FROM ticket WHERE id = ?", [ticket_id])
        return _ticket(dict(rows[0])) if rows else None

    def find_open(self, patient_no: str, exam_name: str) -> Ticket | None:
        rows = self._read(
            "SELECT * FROM ticket WHERE patient_key = ? AND exam_key = ? "
            f"AND status NOT IN ({_CLOSED_SQL})",
            [match_key(patient_no), match_key(exam_name)],
        )
        return _ticket(dict(rows[0])) if rows else None

    def list_open(self) -> list[Ticket]:
        rows = self._read(
            f"SELECT * FROM ticket WHERE status NOT IN ({_CLOSED_SQL}) ORDER BY created_at, rowid"
        )
        return [_ticket(dict(row)) for row in rows]

    def list_closed(self, since: datetime) -> list[Ticket]:
        rows = self._read(
            "SELECT * FROM ticket WHERE closed_at >= ? ORDER BY closed_at DESC", [_text(since)]
        )
        return [_ticket(dict(row)) for row in rows]

    def delete_closed_before(self, cutoff: datetime) -> int:
        return self._write("DELETE FROM ticket WHERE closed_at < ?", [_text(cutoff)]).rowcount

    # --- 기록 ----------------------------------------------------------------

    def add_history(self, entry: HistoryEntry) -> None:
        before = json.dumps(_ticket_row(entry.before), ensure_ascii=False) if entry.before else None
        self._write(
            "INSERT INTO history (ticket_id, at, actor, station, kind, trigger_name, from_status, "
            "to_status, note, source, before_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                entry.ticket_id,
                _text(entry.at),
                entry.actor,
                entry.station,
                entry.kind,
                entry.trigger,
                entry.from_status,
                entry.to_status,
                entry.note,
                entry.source,
                before,
            ],
        )

    def history(self, ticket_id: str) -> list[HistoryEntry]:
        rows = self._read("SELECT * FROM history WHERE ticket_id = ? ORDER BY id", [ticket_id])
        return [
            HistoryEntry(
                ticket_id=row["ticket_id"],
                at=_time(row["at"]),
                actor=row["actor"],
                station=row["station"],
                kind=EntryKind(row["kind"]),
                trigger=Trigger(row["trigger_name"]) if row["trigger_name"] else None,
                from_status=Status(row["from_status"]) if row["from_status"] else None,
                to_status=Status(row["to_status"]) if row["to_status"] else None,
                note=row["note"],
                source=row["source"],
                before=_ticket(json.loads(row["before_json"])) if row["before_json"] else None,
            )
            for row in rows
        ]

    # --- 알림 ----------------------------------------------------------------

    def add_alert(self, alert: Alert) -> None:
        self._write(
            "INSERT INTO alert (ticket_id, kind, audience, status_since, sequence, fired_at, "
            "acked_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                alert.ticket_id,
                alert.kind,
                alert.audience,
                _text(alert.status_since),
                alert.sequence,
                _text(alert.fired_at),
                _text(alert.acked_at) if alert.acked_at else None,
            ],
        )

    def current_alerts(self) -> list[tuple[Alert, Ticket]]:
        rows = self._read(
            "SELECT ticket.*, a.kind AS a_kind, a.audience AS a_audience, "
            "max(a.sequence) AS a_sequence, a.fired_at AS a_fired_at, a.acked_at AS a_acked_at "
            "FROM alert AS a JOIN ticket "
            "ON ticket.id = a.ticket_id AND ticket.status_since = a.status_since "
            "GROUP BY a.ticket_id, a.kind, a.audience ORDER BY a.fired_at"
        )
        found = []
        for row in rows:
            ticket = _ticket(dict(row))
            alert = Alert(
                ticket_id=ticket.id,
                kind=AlertKind(row["a_kind"]),
                audience=Audience(row["a_audience"]),
                status_since=ticket.status_since,
                sequence=row["a_sequence"],
                fired_at=_time(row["a_fired_at"]),
                acked_at=_time(row["a_acked_at"]) if row["a_acked_at"] else None,
            )
            found.append((alert, ticket))
        return found

    def ack_alerts(self, ticket_id: str, audiences: Collection[Audience], at: datetime) -> None:
        for audience in audiences:
            self._write(
                "UPDATE alert SET acked_at = ? "
                "WHERE ticket_id = ? AND audience = ? AND acked_at IS NULL",
                [_text(at), ticket_id, audience],
            )

    # --- 고르는 목록 ---------------------------------------------------------

    def catalog(self) -> list[CatalogItem]:
        return [
            CatalogItem(
                id=row["id"],
                kind=CatalogKind(row["kind"]),
                name=row["name"],
                position=row["position"],
                hidden=bool(row["hidden"]),
                parent_id=row["parent_id"],
            )
            for row in self._read("SELECT * FROM catalog ORDER BY position, id")
        ]

    def add_catalog_item(self, kind: CatalogKind, name: str, parent_id: int | None) -> CatalogItem:
        last = self._read(
            "SELECT max(position) FROM catalog WHERE kind = ? AND parent_id IS ?", [kind, parent_id]
        )[0][0]
        position = 0 if last is None else last + 1
        cursor = self._write(
            "INSERT INTO catalog (kind, parent_id, name, position, hidden) VALUES (?, ?, ?, ?, 0)",
            [kind, parent_id, name, position],
        )
        assert cursor.lastrowid is not None
        return CatalogItem(cursor.lastrowid, kind, name, position, parent_id=parent_id)

    def delete_catalog_item(self, item_id: int) -> None:
        self._write("DELETE FROM catalog WHERE id = ?", [item_id])

    def load_shared_settings(self) -> str | None:
        rows = self._read("SELECT value FROM setting WHERE name = 'shared'")
        return str(rows[0][0]) if rows else None

    def save_shared_settings(self, value: str) -> None:
        self._write(
            "INSERT INTO setting (name, value) VALUES ('shared', ?) "
            "ON CONFLICT (name) DO UPDATE SET value = excluded.value",
            [value],
        )

    def update_catalog_item(self, item: CatalogItem) -> None:
        self._write(
            "UPDATE catalog SET name = ?, position = ?, hidden = ? WHERE id = ?",
            [item.name, item.position, item.hidden, item.id],
        )

    # --- 백업 ----------------------------------------------------------------

    def backup(self, now: datetime, delete_before: datetime) -> None:
        """다 쓴 뒤에 이름을 붙이므로, 도중에 꺼져도 반쪽짜리 백업이 남지 않는다."""
        target = self._backup_dir / f"rx-{now:%Y%m%d-%H%M%S}.db"
        partial = target.with_suffix(".partial")
        try:
            self._backup_dir.mkdir(parents=True, exist_ok=True)
            for leftover in self._backup_dir.glob("*.partial"):
                leftover.unlink()
            copy = sqlite3.connect(partial)
            try:
                with self._lock:
                    self._db.backup(copy)
                copy.execute("PRAGMA journal_mode = DELETE")
            finally:
                copy.close()
            os.replace(partial, target)
            for old in self._backup_dir.glob(BACKUP_PATTERN):
                if old.name < f"rx-{delete_before:%Y%m%d-%H%M%S}.db":
                    old.unlink()
        except (sqlite3.Error, OSError) as error:
            raise StorageError(f"백업하지 못했습니다: {error}") from error


def _text(at: datetime) -> str:
    return at.astimezone(UTC).isoformat(timespec="microseconds")


def _time(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone()


def _ticket_row(ticket: Ticket) -> dict[str, Any]:
    change = ticket.change
    return {
        "id": ticket.id,
        "patient_no": ticket.patient_no,
        "patient_key": match_key(ticket.patient_no),
        "patient_name": ticket.patient_name,
        "exam_name": change.exam_name,
        "exam_key": match_key(change.exam_name),
        "change_kind": change.kind,
        "eye_before": change.eye_before,
        "eye_after": change.eye_after,
        "detail": change.detail,
        "reason": change.reason,
        "owner": ticket.owner,
        "status": ticket.status,
        "status_since": _text(ticket.status_since),
        "created_at": _text(ticket.created_at),
        "message_copied_at": _text(ticket.message_copied_at) if ticket.message_copied_at else None,
        "result_sent_at": _text(ticket.result_sent_at) if ticket.result_sent_at else None,
        "patient_state": ticket.patient_state,
        "status_note": ticket.status_note,
        "memo": ticket.memo,
        "closed_at": _text(ticket.closed_at) if ticket.closed_at else None,
        "version": ticket.version,
    }


def _ticket(row: dict[str, Any]) -> Ticket:
    return Ticket(
        id=row["id"],
        patient_no=row["patient_no"],
        patient_name=row["patient_name"],
        change=RxChange(
            exam_name=row["exam_name"],
            kind=ChangeKind(row["change_kind"]),
            reason=row["reason"],
            eye_before=Eye(row["eye_before"]) if row["eye_before"] else None,
            eye_after=Eye(row["eye_after"]) if row["eye_after"] else None,
            detail=row["detail"],
        ),
        owner=row["owner"],
        status=Status(row["status"]),
        status_since=_time(row["status_since"]),
        created_at=_time(row["created_at"]),
        message_copied_at=_time(row["message_copied_at"]) if row["message_copied_at"] else None,
        result_sent_at=_time(row["result_sent_at"]) if row["result_sent_at"] else None,
        patient_state=PatientState(row["patient_state"]),
        status_note=row["status_note"],
        memo=row["memo"],
        closed_at=_time(row["closed_at"]) if row["closed_at"] else None,
        version=row["version"],
    )
