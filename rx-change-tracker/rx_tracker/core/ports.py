"""core 가 바깥(저장소·알림·아미스)에 요구하는 약속. 바깥 부품은 이 모양만 맞추면 갈아 끼울 수 있다."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from .fsm import Trigger
from .model import Alert, Eye, HistoryEntry, Ticket


class Clock(Protocol):
    def now(self) -> datetime:
        """시간대가 포함된 현재 시각."""
        ...


class Notifier(Protocol):
    def notify(self, alert: Alert, ticket: Ticket) -> None: ...


class TicketRepository(Protocol):
    def add(self, ticket: Ticket, entry: HistoryEntry) -> None:
        """새 건 저장. 티켓과 기록은 함께 저장되거나 함께 실패한다."""
        ...

    def save(self, ticket: Ticket, entry: HistoryEntry) -> None: ...

    def get(self, ticket_id: str) -> Ticket | None: ...

    def find_open(self, patient_no: str, exam_name: str) -> Ticket | None:
        """같은 환자, 같은 검사로 진행 중인 건. 중복 등록 확인용."""
        ...

    def list_open(self) -> list[Ticket]: ...

    def list_closed(self, since: datetime) -> list[Ticket]: ...

    def history(self, ticket_id: str) -> list[HistoryEntry]: ...

    def add_alert(self, alert: Alert) -> bool:
        """이미 울린 알림이면 저장하지 않고 False."""
        ...

    def last_alert(self, ticket_id: str) -> Alert | None: ...

    def ack_alerts(self, ticket_id: str, at: datetime) -> None: ...

    def delete_closed_before(self, cutoff: datetime) -> int: ...

    def backup(self) -> None: ...


# --- 아미스 연결 -----------------------------------------------------------


class Capability(StrEnum):
    READ_PATIENT = "READ_PATIENT"  # 지금 화면의 환자를 읽어 빠른 등록 칸을 채운다
    DETECT_STATUS = "DETECT_STATUS"  # 전달·처방완료·변경불가를 알아챈다


@dataclass(frozen=True, slots=True)
class PatientHint:
    """아미스에서 읽은 환자 정보. 못 읽은 칸은 None 이고, 등록 전에 사람이 확인한다."""

    patient_no: str | None = None
    patient_name: str | None = None
    exam_name: str | None = None


@dataclass(frozen=True, slots=True)
class AmisSignal:
    """아미스에서 '이런 일이 일어난 것 같다'는 신호. 상태를 직접 바꾸지 않는다."""

    trigger: Trigger
    detected_at: datetime
    adapter: str
    confidence: float  # 0~1. 글자를 얼마나 확실히 읽었는지
    patient_no: str | None = None
    exam_name: str | None = None
    eye_after: Eye | None = None
    raw_text: str = ""  # 확인 창에 보여 줄 원문. 저장하지 않는다


@dataclass(frozen=True, slots=True)
class AdapterHealth:
    ok: bool
    message: str = ""


SignalHandler = Callable[[AmisSignal], None]


class AmisAdapter(Protocol):
    """아미스 연결 부품. 읽기만 하고 아미스에 글자를 입력하거나 누르지 않는다."""

    @property
    def key(self) -> str: ...

    @property
    def label(self) -> str: ...

    @property
    def capabilities(self) -> frozenset[Capability]: ...

    def start(self, on_signal: SignalHandler) -> None: ...

    def stop(self) -> None: ...

    def health(self) -> AdapterHealth:
        """연결이 끊기면 화면에 '수동 모드'를 알린다."""
        ...

    def read_patient(self) -> PatientHint | None: ...
