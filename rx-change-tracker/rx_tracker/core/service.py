"""화면이 부르는 단 하나의 창구. 중심 PC 에서 하나만 돌고, 모든 PC 의 명령이 여기로 모인다.

티켓을 바꾸는 명령은 모두 station(어느 PC 의 누구인지)과 seen_version(보고 있던 판 번호)을 받는다.
그 사이 다른 사람이 바꿨으면 아무것도 하지 않고 StaleTicket 을 낸다.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from threading import Lock
from uuid import uuid4

from .errors import (
    DuplicateTicket,
    InvalidInput,
    NotAllowed,
    StaleTicket,
    StorageError,
    TicketNotFound,
)
from .events import (
    AlertRaised,
    Concern,
    EventBus,
    MaintenanceFailed,
    SignalNeedsConfirm,
    TicketChanged,
)
from .fsm import STATUS_LABEL, TRIGGER_LABEL, Status, Transition, Trigger, find_transition
from .messages import compose_request
from .model import (
    PATIENT_STATE_LABEL,
    Alert,
    AlertKind,
    Audience,
    CatalogKind,
    ChangeKind,
    EntryKind,
    HistoryEntry,
    PatientState,
    RxChange,
    Ticket,
)
from .ports import AmisSignal, Clock, Repository
from .roles import (
    CAN_HAND_OVER,
    CAN_MANAGE_CATALOG,
    CAN_REQUEST,
    ROLE_LABEL,
    ROLE_TRIGGERS,
    Role,
    Station,
)
from .routing import MOVE_ALERT, OVERDUE_AUDIENCE, audiences_of, move_audience
from .settings import Settings, SharedSettings
from .text import clean, match_key

MIN_AUTO_CONFIDENCE = 0.9


@dataclass(frozen=True, slots=True)
class AlertView:
    alert: Alert
    ticket: Ticket


@dataclass(frozen=True, slots=True)
class Snapshot:
    """한 PC 의 화면을 그리는 데 필요한 전부."""

    revision: int
    now: datetime  # 중심 PC 의 시각. 경과 시간은 이 값으로 계산한다
    tickets: tuple[Ticket, ...]  # 진행 중인 건. 지연된 것부터, 그다음 오래 기다린 순서
    overdue_ids: frozenset[str]
    alerts: tuple[AlertView, ...]  # 이 PC 가 지금 울려야 하는 것


class SignalResult(StrEnum):
    APPLIED = "APPLIED"
    ASKED = "ASKED"
    IGNORED = "IGNORED"


@dataclass(frozen=True, slots=True)
class _Plan:
    ticket: Ticket
    kind: EntryKind
    note: str = ""
    move: Transition | None = None
    source: str = "manual"
    alert: AlertKind | None = None
    audience: frozenset[Audience] = frozenset()


class TicketService:
    def __init__(
        self, repository: Repository, bus: EventBus, clock: Clock, settings: Settings
    ) -> None:
        self._repo = repository
        self._bus = bus
        self._clock = clock
        stored = repository.load_shared_settings()
        shared = SharedSettings.from_json(stored) if stored is not None else None
        self._settings = settings.with_shared(shared) if shared is not None else settings
        self._started = clock.now()
        self._last_maintenance: datetime | None = None
        self._lock = Lock()  # 아래 두 기억을 지킨다
        self._seen: dict[str, tuple[Station, datetime]] = {}
        self._asked: dict[tuple[object, ...], tuple[tuple[str, int], ...]] = {}

    # --- 설정 ----------------------------------------------------------------

    @property
    def settings(self) -> Settings:
        return self._settings

    def change_settings(self, station: Station, shared: SharedSettings) -> None:
        """모든 PC 에 바로 적용된다."""
        _check_role(station, CAN_MANAGE_CATALOG, "모든 PC의 설정 바꾸기")
        shared = shared.checked()
        with self._repo.transaction():
            self._repo.save_shared_settings(shared.to_json())
        self._settings = self._settings.with_shared(shared)

    # --- 등록과 고치기 -------------------------------------------------------

    def create(
        self, station: Station, patient_no: str, patient_name: str, change: RxChange, memo: str = ""
    ) -> Ticket:
        """진행 중인 같은 건이 있으면 DuplicateTicket."""
        _check_role(station, CAN_REQUEST, "등록")
        owner = _user(station)
        patient_no = clean(patient_no).replace(" ", "")
        digits = self._settings.patient_no_digits
        if not (patient_no.isascii() and patient_no.isdigit() and len(patient_no) == digits):
            raise InvalidInput(f"환자 등록번호는 숫자 {digits}자리입니다.")
        now = self._clock.now()
        with self._repo.transaction():
            change = self._checked_change(change)
            ticket = Ticket(
                id=uuid4().hex,
                patient_no=patient_no,
                patient_name=clean(patient_name),
                change=change,
                owner=owner,
                status=Status.REQUESTED,
                status_since=now,
                created_at=now,
                memo=clean(memo),
            )
            self._check_duplicate(ticket)
            self._repo.add_ticket(ticket)
            entry = _entry(station, ticket, EntryKind.CREATED, now, to_status=Status.REQUESTED)
            self._repo.add_history(entry)
            alerts = self._raise(
                station, ticket, AlertKind.NEW_REQUEST, frozenset({Audience.RECEPTION}), now
            )
        self._publish(ticket, entry, alerts)
        return ticket

    def edit(
        self, station: Station, ticket_id: str, seen_version: int, change: RxChange
    ) -> Ticket:
        """간호사에게 넘어간 뒤에는 고칠 수 없다. 이미 옛 내용으로 처방을 바꾸고 있을 수 있다."""
        _check_role(station, CAN_REQUEST, "내용 고치기")

        def plan(ticket: Ticket, now: datetime) -> _Plan:
            if ticket.status not in (Status.REQUESTED, Status.REJECTED):
                raise NotAllowed(
                    f"'{STATUS_LABEL[ticket.status]}' 단계에서는 내용을 고칠 수 없습니다. "
                    "취소하고 새로 등록하거나, 처방완료 뒤 다시 요청해 주세요."
                )
            edited = replace(
                ticket, change=self._checked_change(change), message_copied_at=None
            )
            self._check_duplicate(edited)
            told = ticket.status == Status.REQUESTED  # 변경불가면 다시 요청할 때 알린다
            return _Plan(
                edited,
                EntryKind.EDITED,
                alert=AlertKind.EDITED if told else None,
                audience=frozenset({Audience.RECEPTION}),
            )

        return self._apply(station, ticket_id, seen_version, plan)

    def set_memo(self, station: Station, ticket_id: str, seen_version: int, memo: str) -> Ticket:
        return self._apply(
            station,
            ticket_id,
            seen_version,
            lambda ticket, now: _Plan(replace(ticket, memo=clean(memo)), EntryKind.EDITED),
        )

    def hand_over(
        self, station: Station, ticket_id: str, seen_version: int, new_owner: str
    ) -> Ticket:
        _check_role(station, CAN_HAND_OVER, "담당자 바꾸기")
        new_owner = clean(new_owner)
        if not new_owner:
            raise InvalidInput("새 담당자를 골라 주세요.")
        return self._apply(
            station,
            ticket_id,
            seen_version,
            lambda ticket, now: _Plan(
                replace(ticket, owner=new_owner),
                EntryKind.HANDED_OVER,
                note=f"{ticket.owner} → {new_owner}",
                alert=AlertKind.HANDED_OVER,
                audience=frozenset({Audience.OWNER}),
            ),
        )

    # --- 상태 이동 -----------------------------------------------------------

    def move(
        self, station: Station, ticket_id: str, seen_version: int, trigger: Trigger, reason: str = ""
    ) -> Ticket:
        if trigger not in ROLE_TRIGGERS[station.role]:
            raise NotAllowed(
                f"'{TRIGGER_LABEL[trigger]}'은(는) {ROLE_LABEL[station.role]} PC에서 "
                "누를 수 없습니다."
            )
        return self._move(station, ticket_id, seen_version, trigger, reason, "manual")

    def _move(
        self,
        station: Station,
        ticket_id: str,
        seen_version: int,
        trigger: Trigger,
        reason: str,
        source: str,
    ) -> Ticket:
        reason = clean(reason)

        def plan(ticket: Ticket, now: datetime) -> _Plan:
            step = find_transition(ticket.status, trigger)
            if step is None:
                raise NotAllowed(
                    f"'{STATUS_LABEL[ticket.status]}' 단계에서는 "
                    f"'{TRIGGER_LABEL[trigger]}'을(를) 누를 수 없습니다."
                )
            if step.needs_reason and not reason:
                raise InvalidInput("사유를 적어 주세요.")
            if step.needs_closing_checks:
                _check_closing(ticket)
            moved = replace(
                ticket,
                status=step.target,
                status_since=now,
                status_note=reason,
                closed_at=now if step.target in (Status.SENT, Status.CANCELED) else None,
            )
            if trigger == Trigger.REREQUEST:
                guided = ticket.patient_state == PatientState.GUIDED
                moved = replace(
                    moved,
                    message_copied_at=None,
                    result_sent_at=None,
                    patient_state=PatientState.WAITING if guided else ticket.patient_state,
                )
            return _Plan(
                moved,
                EntryKind.MOVED,
                note=reason,
                move=step,
                source=source,
                alert=MOVE_ALERT.get(trigger),
                audience=move_audience(trigger, ticket.status),
            )

        return self._apply(station, ticket_id, seen_version, plan, allow_closed=True)

    def undo(self, station: Station, ticket_id: str, seen_version: int) -> Ticket:
        """마지막 상태 이동 하나만 되돌린다. 단계 경과 시간도 원래대로 돌아간다."""

        def plan(ticket: Ticket, now: datetime) -> _Plan:
            moves = [
                e
                for e in self._repo.history(ticket_id)
                if e.kind in (EntryKind.MOVED, EntryKind.UNDONE)
            ]
            last = moves[-1] if moves else None
            if last is None or last.before is None or last.trigger is None:
                raise NotAllowed("되돌릴 것이 없습니다. 마지막에 누른 것 하나만 되돌릴 수 있습니다.")
            same_person = match_key(last.actor) == match_key(station.user)
            if last.station != station.id and not same_person:
                raise NotAllowed(
                    f"{last.actor}님이 누른 것입니다. 누른 사람이나 누른 PC에서만 되돌릴 수 있습니다."
                )
            before = last.before
            restored = replace(
                ticket,
                status=before.status,
                status_since=before.status_since,
                status_note=before.status_note,
                closed_at=None,
                result_sent_at=before.result_sent_at,
            )
            if last.trigger == Trigger.REREQUEST:
                waiting = ticket.patient_state == PatientState.WAITING
                restored = replace(
                    restored,
                    message_copied_at=before.message_copied_at,
                    patient_state=before.patient_state if waiting else ticket.patient_state,
                )
            self._check_duplicate(restored)
            # 잘못 누른 알림을 이미 받은 사람에게, 없던 일이 됐다고 알린다
            return _Plan(
                restored,
                EntryKind.UNDONE,
                note=TRIGGER_LABEL[last.trigger],
                alert=AlertKind.UNDONE,
                audience=move_audience(last.trigger, before.status),
            )

        return self._apply(station, ticket_id, seen_version, plan, allow_closed=True)

    def set_result_sent(
        self, station: Station, ticket_id: str, seen_version: int, sent: bool
    ) -> Ticket:
        _check_role(station, CAN_REQUEST, "결과 전송 체크")

        def plan(ticket: Ticket, now: datetime) -> _Plan:
            if ticket.status != Status.RX_CHANGED:
                raise NotAllowed("결과 전송은 처방완료 단계에서 체크할 수 있습니다.")
            return _Plan(
                replace(ticket, result_sent_at=now if sent else None),
                EntryKind.CHECKED,
                note="결과 전송" if sent else "결과 전송 해제",
            )

        return self._apply(station, ticket_id, seen_version, plan)

    def set_patient_state(
        self, station: Station, ticket_id: str, seen_version: int, state: PatientState
    ) -> Ticket:
        return self._apply(
            station,
            ticket_id,
            seen_version,
            lambda ticket, now: _Plan(
                replace(ticket, patient_state=state), EntryKind.CHECKED, note=PATIENT_STATE_LABEL[state]
            ),
        )

    def request_message(self, station: Station, ticket_id: str) -> tuple[str, Ticket]:
        """아미스에 붙여 넣을 문구를 만들고, 복사한 시각을 남긴다."""
        rerequests = [
            e.note
            for e in self._repo.history(ticket_id)
            if e.kind == EntryKind.MOVED and e.trigger == Trigger.REREQUEST
        ]
        ticket = self._apply(
            station,
            ticket_id,
            None,
            lambda ticket, now: _Plan(
                replace(ticket, message_copied_at=now), EntryKind.CHECKED, note="메시지 복사"
            ),
        )
        reason = rerequests[-1] if rerequests else None
        return compose_request(ticket, self._settings.message_template, reason), ticket

    # --- 보기와 알림 ---------------------------------------------------------

    def snapshot(self, station: Station, known_revision: int | None = None) -> Snapshot | None:
        """바뀐 것이 없으면 None. 모든 PC 가 몇 초마다 부르고, 부른 PC 는 켜져 있는 것으로 본다.

        사람이나 역할을 바꾼 직후에는 known_revision 없이 부른다.
        """
        now = self._clock.now()
        with self._lock:
            self._seen[station.id] = (station, now)
        if known_revision is not None and known_revision == self._repo.revision():
            return None
        with self._repo.transaction():
            revision = self._repo.revision()
            tickets = self._repo.list_open()
            current = self._repo.current_alerts()
        overdue = frozenset(t.id for t in tickets if self.is_overdue(t, now))
        tickets.sort(key=lambda t: (t.id not in overdue, t.status_since))
        # 혼자 쓰는 PC 는 여러 역할을 겸하므로 같은 알림이 겹칠 수 있다. 하나만 남긴다
        mine = {
            (alert.ticket_id, alert.kind): AlertView(alert, ticket)
            for alert, ticket in current
            if alert.acked_at is None and alert.audience in audiences_of(station, ticket)
        }
        return Snapshot(revision, now, tuple(tickets), overdue, tuple(mine.values()))

    def list_closed(self, since: datetime) -> list[Ticket]:
        return self._repo.list_closed(since)

    def history(self, ticket_id: str) -> list[HistoryEntry]:
        return self._repo.history(ticket_id)

    def is_overdue(self, ticket: Ticket, now: datetime) -> bool:
        limit = self._settings.overdue_after.get(ticket.status)
        return limit is not None and now - ticket.status_since >= limit

    def acknowledge(self, station: Station, ticket_id: str) -> None:
        """이 PC 가 받은 알림만 끈다. 다른 역할이 받은 알림은 계속 울린다."""
        now = self._clock.now()
        with self._repo.transaction():
            ticket = self._repo.get(ticket_id)
            if ticket is None:
                return
            self._repo.ack_alerts(ticket_id, audiences_of(station, ticket), now)

    def tick(self) -> None:
        """중심 PC 에서 몇 초마다 부른다. 저장된 시각으로 계산하므로 껐다 켜도 이어진다."""
        now = self._clock.now()
        raised: list[AlertView] = []
        with self._repo.transaction():
            current = {
                (alert.ticket_id, alert.kind, alert.audience): (alert, ticket)
                for alert, ticket in self._repo.current_alerts()
            }
            for ticket in self._repo.list_open():
                if not self.is_overdue(ticket, now):
                    continue
                for audience in sorted(OVERDUE_AUDIENCE[ticket.status]):
                    last = current.get((ticket.id, AlertKind.OVERDUE, audience))
                    if last is None:
                        sequence = 0
                    elif (
                        last[0].acked_at is None
                        and now - last[0].fired_at >= self._settings.repeat_alert_every
                    ):
                        sequence = last[0].sequence + 1
                    else:
                        continue
                    raised.append(self._add(ticket, AlertKind.OVERDUE, audience, sequence, now))
            reported = {
                ticket_id for ticket_id, kind, _ in current if kind == AlertKind.OWNER_ABSENT
            }
            for alert, ticket in current.values():
                if (
                    alert.audience == Audience.OWNER
                    and alert.acked_at is None
                    and (ticket.id, alert.kind, Audience.RECEPTION) not in current
                    and ticket.id not in reported
                    and now - alert.fired_at >= self._settings.owner_absent_after
                    and self._is_absent(ticket.owner, now)
                ):
                    reported.add(ticket.id)
                    raised.append(
                        self._add(ticket, AlertKind.OWNER_ABSENT, Audience.RECEPTION, 0, now)
                    )
        for view in raised:
            self._bus.publish(AlertRaised(view.alert, view.ticket))
        self._maintain(now)

    def _is_absent(self, owner: str, now: datetime) -> bool:
        window = self._settings.owner_absent_after
        if now - self._started < window:
            return False  # 막 켠 직후에는 다른 PC 들이 아직 연결하지 못했을 수 있다
        with self._lock:
            seen = tuple(self._seen.values())
        return not any(
            station.role in (Role.EXAMINER, Role.SOLO)
            and match_key(station.user) == match_key(owner)
            and now - at < window
            for station, at in seen
        )

    def _maintain(self, now: datetime) -> None:
        last = self._last_maintenance
        if last is not None and now - last < self._settings.maintenance_every:
            return
        self._last_maintenance = now
        try:
            with self._repo.transaction():
                self._repo.delete_closed_before(now - self._settings.keep_closed_for)
            self._repo.backup(now, delete_before=now - self._settings.keep_backups_for)
        except StorageError as error:
            self._bus.publish(MaintenanceFailed(str(error)))

    # --- 아미스 신호 ---------------------------------------------------------

    def handle_signal(self, station: Station, signal: AmisSignal) -> SignalResult:
        """딱 한 건과 맞고, 눈·날짜·기존 처방 취소까지 확인됐고, 자동 반영이 켜진 때만 바로 바꾼다."""
        if signal.trigger not in ROLE_TRIGGERS[station.role]:
            return SignalResult.IGNORED
        now = self._clock.now()
        matches = [
            t
            for t in self._repo.list_open()
            if (signal.patient_no is None or match_key(signal.patient_no) == t.patient_no.casefold())
            and (
                signal.exam_name is None
                or match_key(signal.exam_name) == match_key(t.change.exam_name)
            )
        ]
        candidates = tuple(t for t in matches if find_transition(t.status, signal.trigger))
        if not candidates:
            return SignalResult.IGNORED  # 요청이 없는 환자이거나 이미 반영된 내용

        concerns = _concerns(signal, candidates[0], now) if len(candidates) == 1 else ()
        if (
            self._settings.auto_apply_signals
            and len(candidates) == 1
            and signal.patient_no is not None
            and signal.trigger in (Trigger.NOTIFY_NURSE, Trigger.CONFIRM_RX)
            and not concerns
        ):
            only = candidates[0]
            try:
                self._move(station, only.id, only.version, signal.trigger, "", signal.adapter)
            except StaleTicket:
                return SignalResult.IGNORED  # 그 사이 누군가 눌렀다
            return SignalResult.APPLIED

        # 화면을 계속 읽으면 같은 신호가 반복해서 온다. 상황이 그대로면 다시 묻지 않는다
        key = (
            station.id,
            signal.trigger,
            signal.patient_no,
            signal.exam_name,
            signal.eye_after,
            signal.prescribed_on,
            signal.original_canceled,
        )
        versions = tuple((t.id, t.version) for t in candidates)
        with self._lock:
            if self._asked.get(key) == versions:
                return SignalResult.IGNORED
            self._asked[key] = versions
        self._bus.publish(SignalNeedsConfirm(station.id, signal, candidates, concerns))
        return SignalResult.ASKED

    # --- 공통 ----------------------------------------------------------------

    def _apply(
        self,
        station: Station,
        ticket_id: str,
        seen_version: int | None,
        plan: Callable[[Ticket, datetime], _Plan],
        allow_closed: bool = False,
    ) -> Ticket:
        _user(station)
        now = self._clock.now()
        with self._repo.transaction():
            before = self._repo.get(ticket_id)
            if before is None:
                raise TicketNotFound()
            if seen_version is not None and seen_version != before.version:
                raise StaleTicket(before, self._repo.history(ticket_id)[-1])
            if before.is_closed and not allow_closed:
                raise NotAllowed("이미 끝난 건은 고칠 수 없습니다.")
            planned = plan(before, now)
            after = replace(planned.ticket, version=before.version + 1)
            self._repo.update_ticket(after)
            entry = _entry(
                station,
                after,
                planned.kind,
                now,
                trigger=planned.move.trigger if planned.move else None,
                from_status=before.status if before.status != after.status else None,
                to_status=after.status if before.status != after.status else None,
                note=planned.note,
                source=planned.source,
                before=before if planned.move else None,
            )
            self._repo.add_history(entry)
            alerts = (
                self._raise(station, after, planned.alert, planned.audience, now)
                if planned.alert
                else []
            )
        self._publish(after, entry, alerts)
        return after

    def _raise(
        self,
        station: Station,
        ticket: Ticket,
        kind: AlertKind,
        audience: frozenset[Audience],
        now: datetime,
    ) -> list[AlertView]:
        """누른 PC 가 받을 알림은 만들지 않는다. 자기가 한 일은 이미 안다."""
        targets = audience - audiences_of(station, ticket)
        last = {
            alert.audience: alert.sequence
            for alert, _ in self._repo.current_alerts()
            if alert.ticket_id == ticket.id and alert.kind == kind
        }
        return [
            self._add(ticket, kind, target, last.get(target, -1) + 1, now)
            for target in sorted(targets)
        ]

    def _add(
        self, ticket: Ticket, kind: AlertKind, audience: Audience, sequence: int, now: datetime
    ) -> AlertView:
        alert = Alert(ticket.id, kind, audience, ticket.status_since, sequence, now)
        self._repo.add_alert(alert)
        return AlertView(alert, ticket)

    def _publish(self, ticket: Ticket, entry: HistoryEntry, alerts: list[AlertView]) -> None:
        self._bus.publish(TicketChanged(ticket, entry))
        for view in alerts:
            self._bus.publish(AlertRaised(view.alert, view.ticket))

    def _check_duplicate(self, ticket: Ticket) -> None:
        existing = self._repo.find_open(ticket.patient_no, ticket.change.exam_name)
        if existing is not None and existing.id != ticket.id:
            raise DuplicateTicket(existing)

    def _checked_change(self, change: RxChange) -> RxChange:
        exam_name = clean(change.exam_name)
        for item in self._repo.catalog():
            if item.kind == CatalogKind.EXAM and match_key(item.name) == match_key(exam_name):
                exam_name = item.name  # 직접 적었어도 목록에 있는 검사면 목록의 이름으로 맞춘다
        change = replace(
            change, exam_name=exam_name, reason=clean(change.reason), detail=clean(change.detail)
        )
        if not change.exam_name:
            raise InvalidInput("검사 이름을 고르거나 적어 주세요.")
        if not change.reason:
            raise InvalidInput("사유를 고르거나 적어 주세요.")
        if change.kind == ChangeKind.EYE:
            if change.eye_before is None or change.eye_after is None:
                raise InvalidInput("바꾸기 전과 바꾼 뒤의 눈을 모두 골라 주세요. (우안/좌안/양안)")
            if change.eye_before == change.eye_after:
                raise InvalidInput("바꾸기 전과 바꾼 뒤의 눈이 같습니다.")
        elif change.eye_before is not None or change.eye_after is not None:
            raise InvalidInput("촬영 눈 변경이 아니면 눈을 고르지 않습니다.")
        if change.kind in (ChangeKind.EXAM, ChangeKind.OTHER) and not change.detail:
            raise InvalidInput("무엇으로 바꾸는지 적어 주세요.")
        return change


def _entry(
    station: Station,
    ticket: Ticket,
    kind: EntryKind,
    now: datetime,
    *,
    trigger: Trigger | None = None,
    from_status: Status | None = None,
    to_status: Status | None = None,
    note: str = "",
    source: str = "manual",
    before: Ticket | None = None,
) -> HistoryEntry:
    return HistoryEntry(
        ticket_id=ticket.id,
        at=now,
        actor=clean(station.user),
        station=station.id,
        kind=kind,
        trigger=trigger,
        from_status=from_status,
        to_status=to_status,
        note=note,
        source=source,
        before=before,
    )


def _user(station: Station) -> str:
    user = clean(station.user)
    if not user:
        raise InvalidInput("먼저 화면 위에서 작업자 이름을 골라 주세요.")
    return user


def _check_role(station: Station, allowed: frozenset[Role], what: str) -> None:
    if station.role not in allowed:
        raise NotAllowed(f"{what}은(는) {ROLE_LABEL[station.role]} PC에서 할 수 없습니다.")


def _check_closing(ticket: Ticket) -> None:
    missing = []
    if ticket.result_sent_at is None:
        missing.append("결과 전송")
    if ticket.patient_state == PatientState.WAITING:
        missing.append("환자 안내(또는 퇴실)")
    if missing:
        raise InvalidInput(f"아직 남은 일이 있습니다: {', '.join(missing)}")


def _concerns(signal: AmisSignal, ticket: Ticket, now: datetime) -> tuple[Concern, ...]:
    """읽은 값이 하나라도 없으면 '확인됨'으로 치지 않는다."""
    found: list[Concern] = []
    verified = signal.confidence >= MIN_AUTO_CONFIDENCE
    if signal.trigger == Trigger.CONFIRM_RX:
        wanted = ticket.change.eye_after
        if wanted is None or signal.eye_after is None:
            verified = False
        elif signal.eye_after != wanted:
            found.append(Concern.WRONG_EYE)
        if signal.prescribed_on is None:
            verified = False
        elif signal.prescribed_on != ticket.created_at.astimezone(now.tzinfo).date():
            found.append(Concern.OTHER_DATE)
        if signal.original_canceled is None:
            verified = False
        elif not signal.original_canceled:
            found.append(Concern.ORIGINAL_REMAINS)
    if not verified:
        found.append(Concern.NOT_VERIFIED)
    return tuple(found)
