"""프로그램 안에서 주고받는 소식. 화면·소리·미니 창은 필요한 소식만 구독한다."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, TypeVar

from .model import Alert, HistoryEntry, Ticket
from .ports import AdapterHealth, AmisSignal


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
class SignalNeedsConfirm:
    """아미스 신호를 사람이 확인해야 한다. candidates 가 비면 맞는 건을 찾지 못한 것이다."""

    signal: AmisSignal
    candidates: tuple[Ticket, ...]


@dataclass(frozen=True, slots=True)
class AdapterHealthChanged:
    adapter: str
    health: AdapterHealth


Event = TicketChanged | AlertRaised | SignalNeedsConfirm | AdapterHealthChanged
E = TypeVar("E", bound=Event)


class EventBus(Protocol):
    def subscribe(self, event_type: type[E], handler: Callable[[E], None]) -> Callable[[], None]:
        """돌려받은 함수를 부르면 구독이 끝난다."""
        ...

    def publish(self, event: Event) -> None:
        """한 구독자가 오류를 내도 나머지 구독자에게는 전달한다."""
        ...
