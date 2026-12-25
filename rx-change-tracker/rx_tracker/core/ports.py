"""core 가 바깥(저장소·아미스)에 요구하는 약속. 바깥 부품은 이 모양만 맞추면 갈아 끼울 수 있다."""

from collections.abc import Callable, Collection
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Protocol

from .fsm import Trigger
from .model import Alert, Audience, CatalogItem, CatalogKind, Eye, HistoryEntry, Ticket


class Clock(Protocol):
    def now(self) -> datetime:
        """시간대가 포함된 현재 시각."""
        ...


class Repository(Protocol):
    def transaction(self) -> AbstractContextManager[None]:
        """안에서 한 일은 모두 저장되거나 모두 없던 일이 된다. 쓰기는 이 안에서만 할 수 있다.

        한 번에 하나씩만 들어가므로, 안에서 읽은 값은 쓸 때까지 바뀌지 않는다.
        """
        ...

    def revision(self) -> int:
        """무엇이든 저장될 때마다 늘어난다. 다른 PC 가 새로 받을 것이 있는지 확인하는 값."""
        ...

    def add_ticket(self, ticket: Ticket) -> None: ...

    def update_ticket(self, ticket: Ticket) -> None: ...

    def get(self, ticket_id: str) -> Ticket | None: ...

    def find_open(self, patient_no: str, exam_name: str) -> Ticket | None: ...

    def list_open(self) -> list[Ticket]: ...

    def list_closed(self, since: datetime) -> list[Ticket]: ...

    def add_history(self, entry: HistoryEntry) -> None: ...

    def history(self, ticket_id: str) -> list[HistoryEntry]:
        """오래된 것부터."""
        ...

    def add_alert(self, alert: Alert) -> None: ...

    def current_alerts(self) -> list[tuple[Alert, Ticket]]:
        """지금 단계에서 울린 알림. 같은 일이 여러 번 울렸으면 마지막 것만."""
        ...

    def ack_alerts(self, ticket_id: str, audiences: Collection[Audience], at: datetime) -> None: ...

    def catalog(self) -> list[CatalogItem]:
        """숨긴 것까지 모두, 보이는 순서대로."""
        ...

    def add_catalog_item(self, kind: CatalogKind, name: str, parent_id: int | None) -> CatalogItem:
        """맨 뒤에 붙인다."""
        ...

    def update_catalog_item(self, item: CatalogItem) -> None: ...

    def delete_catalog_item(self, item_id: int) -> None: ...

    def load_shared_settings(self) -> str | None: ...

    def save_shared_settings(self, value: str) -> None: ...

    def delete_closed_before(self, cutoff: datetime) -> int: ...

    def backup(self, now: datetime, delete_before: datetime) -> None: ...


# --- 아미스 연결 -----------------------------------------------------------


class Capability(StrEnum):
    READ_PATIENT = "READ_PATIENT"  # 지금 화면의 환자를 읽어 빠른 등록 칸을 채운다
    DETECT_STATUS = "DETECT_STATUS"  # 사람이 연 처방목록을 읽어 처방이 바뀌었는지 비교한다


@dataclass(frozen=True, slots=True)
class PatientHint:
    """아미스에서 읽은 환자 정보. 못 읽은 칸은 None 이고, 등록 전에 사람이 확인한다."""

    patient_no: str | None = None
    patient_name: str | None = None
    exam_name: str | None = None
    source: str = "아미스에 열린 환자"  # 어디서 읽었는지. 넣기 단추에 보인다


@dataclass(frozen=True, slots=True)
class AmisSignal:
    """아미스에서 '이런 일이 일어난 것 같다'는 신호. 상태를 직접 바꾸지 않는다.

    읽지 못한 값은 None 으로 둔다. 짐작해서 채우면 안 된다.
    """

    trigger: Trigger
    adapter: str
    confidence: float  # 0~1. 글자를 얼마나 확실히 읽었는지
    patient_no: str | None = None
    exam_name: str | None = None
    eye_after: Eye | None = None
    prescribed_on: date | None = None  # 새 처방의 날짜
    original_canceled: bool | None = None  # 기존 처방이 없어졌거나 취소됐는지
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
