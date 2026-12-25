"""PC 한 대(자리 하나)와 중심 PC 사이의 연결. 화면은 모두 이것만 보고 그린다."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, Signal

from ..core.catalog import CatalogService
from ..core.errors import DuplicateTicket, StaleTicket, TrackerError
from ..core.model import CatalogKind, Ticket
from ..core.roles import Station
from ..core.service import AlertView, Snapshot, TicketService
from ..core.text import match_key


@dataclass(frozen=True, slots=True)
class Notice:
    """화면 아래에 잠깐 보여 줄 한 줄."""

    text: str
    problem: bool = False
    undo: Ticket | None = None  # 있으면 '되돌리기' 단추를 붙인다
    show: Ticket | None = None  # 있으면 그 건을 찾아 보여 준다


class Session(QObject):
    refreshed = Signal()  # 목록이나 알림이 바뀜
    rang = Signal(list)  # 새로 울려야 하는 AlertView 들
    said = Signal(Notice)
    station_changed = Signal()

    def __init__(
        self,
        tickets: TicketService,
        catalog: CatalogService,
        station: Station,
        practice: bool = False,
    ) -> None:
        super().__init__()
        self.practice = practice
        self.trouble = ""  # 아미스 읽기가 멈췄을 때의 설명
        self.tickets = tickets
        self.catalog = catalog
        self.station = station
        self.snapshot: Snapshot | None = None
        self._ahead = timedelta()  # 중심 PC 시계가 이 PC 시계보다 앞선 만큼
        self._rung: set[tuple[object, ...]] = set()

    def now(self) -> datetime:
        return datetime.now().astimezone() + self._ahead

    def change_station(self, station: Station) -> None:
        self.station = station
        self._rung.clear()
        self.snapshot = None
        self.poll()
        self.station_changed.emit()

    def set_trouble(self, text: str) -> None:
        self.trouble = text
        self.refreshed.emit()

    def refresh(self) -> None:
        """바뀐 것이 없어도 새로 받는다."""
        self.snapshot = None
        self.poll()

    def poll(self) -> None:
        known = self.snapshot.revision if self.snapshot else None
        try:
            snapshot = self.tickets.snapshot(self.station, known)
        except TrackerError as error:
            self.said.emit(Notice(str(error), problem=True))
            return
        if snapshot is None:
            return
        self.snapshot = snapshot
        self._ahead = snapshot.now - datetime.now().astimezone()
        self.refreshed.emit()
        fresh = [view for view in snapshot.alerts if self._key(view) not in self._rung]
        self._rung.update(self._key(view) for view in fresh)
        if fresh:
            self.rang.emit(fresh)

    @staticmethod
    def _key(view: AlertView) -> tuple[object, ...]:
        alert = view.alert
        return alert.ticket_id, alert.kind, alert.status_since, alert.sequence

    # --- 보기 ----------------------------------------------------------------

    @property
    def open_tickets(self) -> tuple[Ticket, ...]:
        return self.snapshot.tickets if self.snapshot else ()

    @property
    def alerts(self) -> tuple[AlertView, ...]:
        return self.snapshot.alerts if self.snapshot else ()

    def is_overdue(self, ticket: Ticket) -> bool:
        return self.snapshot is not None and ticket.id in self.snapshot.overdue_ids

    def is_mine(self, ticket: Ticket) -> bool:
        return match_key(ticket.owner) == match_key(self.station.user)

    def people(self) -> list[str]:
        """고를 수 있는 이름: 직원 목록, 그리고 지금 일을 맡고 있는 사람."""
        names = [item.name for item in self.catalog.items(CatalogKind.STAFF)]
        for name in (self.station.user, *(t.owner for t in self.open_tickets)):
            if name and match_key(name) not in {match_key(known) for known in names}:
                names.append(name)
        return names

    # --- 하기 ----------------------------------------------------------------

    def act(
        self, command: Callable[[], Ticket], done: str | None = None, undoable: bool = False
    ) -> Ticket | None:
        """명령을 보내고 결과를 한 줄로 알린다. 막혔으면 None."""
        try:
            ticket = command()
        except DuplicateTicket as error:
            self.poll()
            self.said.emit(Notice(str(error), problem=True, show=error.existing))
            return None
        except StaleTicket as error:
            self.poll()
            self.said.emit(Notice(str(error), problem=True, show=error.latest))
            return None
        except TrackerError as error:
            self.poll()
            self.said.emit(Notice(str(error), problem=True))
            return None
        self.poll()
        if done:
            self.said.emit(Notice(done, undo=ticket if undoable else None))
        return ticket

    def acknowledge(self, ticket_id: str) -> None:
        try:
            self.tickets.acknowledge(self.station, ticket_id)
        except TrackerError as error:
            self.said.emit(Notice(str(error), problem=True))
        self.poll()
