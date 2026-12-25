"""프로그램 안에서 주고받는 소식. 화면·소리·미니 창은 필요한 소식만 구독한다."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from threading import Lock
from typing import Any, TypeVar

from .model import Alert, HistoryEntry, Ticket
from .ports import AdapterHealth, AmisSignal

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TicketChanged:
    """등록, 상태 이동, 인계, 체크 등 티켓이 바뀐 모든 경우."""

    ticket: Ticket
    entry: HistoryEntry


@dataclass(frozen=True, slots=True)
class AlertRaised:
    alert: Alert
    ticket: Ticket


@dataclass(frozen=True, slots=True)
class CatalogChanged:
    pass


class Concern(StrEnum):
    """아미스에서 읽은 내용을 그대로 믿으면 안 되는 이유."""

    WRONG_EYE = "WRONG_EYE"
    OTHER_DATE = "OTHER_DATE"
    ORIGINAL_REMAINS = "ORIGINAL_REMAINS"
    NOT_VERIFIED = "NOT_VERIFIED"


CONCERN_LABEL: dict[Concern, str] = {
    Concern.WRONG_EYE: "요청한 눈과 다릅니다",
    Concern.OTHER_DATE: "다른 날짜의 처방입니다",
    Concern.ORIGINAL_REMAINS: "기존 처방이 아직 남아 있습니다",
    Concern.NOT_VERIFIED: "일부 내용을 확실히 읽지 못했습니다",
}


@dataclass(frozen=True, slots=True)
class SignalNeedsConfirm:
    """아미스 신호를 사람이 확인해야 한다. candidates 가 여럿이면 어느 건인지 고른다."""

    station_id: str
    signal: AmisSignal
    candidates: tuple[Ticket, ...]
    concerns: tuple[Concern, ...]


@dataclass(frozen=True, slots=True)
class AdapterHealthChanged:
    adapter: str
    health: AdapterHealth


@dataclass(frozen=True, slots=True)
class MaintenanceFailed:
    """백업이나 오래된 자료 정리에 실패. 프로그램은 계속 돌고, 다음 차례에 다시 시도한다."""

    message: str


Event = (
    TicketChanged
    | AlertRaised
    | CatalogChanged
    | SignalNeedsConfirm
    | AdapterHealthChanged
    | MaintenanceFailed
)
E = TypeVar("E", bound=Event)


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[type[Any], list[Callable[[Any], None]]] = {}
        self._lock = Lock()

    def subscribe(self, event_type: type[E], handler: Callable[[E], None]) -> Callable[[], None]:
        """돌려받은 함수를 부르면 구독이 끝난다."""
        with self._lock:
            self._handlers.setdefault(event_type, []).append(handler)

        def unsubscribe() -> None:
            with self._lock:
                if handler in self._handlers[event_type]:
                    self._handlers[event_type].remove(handler)

        return unsubscribe

    def publish(self, event: Event) -> None:
        """한 구독자가 오류를 내도 나머지 구독자에게는 전달한다."""
        with self._lock:
            handlers = tuple(self._handlers.get(type(event), ()))
        for handler in handlers:
            try:
                handler(event)
            except Exception:
                # 티켓 내용(환자 정보)은 로그에 남기지 않는다
                log.exception("%s 소식을 처리하지 못했습니다", type(event).__name__)
