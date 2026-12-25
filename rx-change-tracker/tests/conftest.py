from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from rx_tracker.core.model import AlertKind, ChangeKind, Eye, RxChange, Ticket
from rx_tracker.core.roles import Role, Station
from rx_tracker.core.settings import Settings
from rx_tracker.engine import Engine, open_engine

KIM = Station("room-1", "1번 검사실", Role.EXAMINER, "김검사")
LEE = Station("room-2", "2번 검사실", Role.EXAMINER, "이검사")
DESK = Station("desk", "접수대", Role.RECEPTION, "박접수")
NURSE = Station("nurse", "안과 외래", Role.NURSE, "최간호")
SOLO = Station("solo", "혼자", Role.SOLO, "김검사")

OCT_RIGHT = RxChange("SPECTRALIS OCT", ChangeKind.EYE, "좌안 촬영 불가", Eye.OU, Eye.OD)


class FakeClock:
    def __init__(self) -> None:
        self.at = datetime(2026, 1, 2, 9, 0, tzinfo=timezone(timedelta(hours=9)))

    def now(self) -> datetime:
        return self.at

    def forward(self, **amount: float) -> None:
        self.at += timedelta(**amount)


class Hospital:
    """여러 PC 가 중심 PC 하나에 붙어 있는 검사실."""

    def __init__(self, engine: Engine, clock: FakeClock) -> None:
        self.engine = engine
        self.clock = clock
        self.tickets = engine.tickets
        self.catalog = engine.catalog

    def request(self, station: Station = KIM, no: str = "00000001") -> Ticket:
        return self.tickets.create(station, no, "연습환자", OCT_RIGHT)

    def ringing(self, station: Station) -> list[AlertKind]:
        snapshot = self.tickets.snapshot(station)
        assert snapshot is not None
        return [view.alert.kind for view in snapshot.alerts]

    def wait(self, *present: Station, **amount: float) -> None:
        """present 는 그동안 켜져 있던 PC."""
        self.clock.forward(**amount)
        for station in present:
            self.tickets.snapshot(station)
        self.tickets.tick()


@pytest.fixture
def open_hospital(tmp_path: Path) -> Iterator[Callable[..., Hospital]]:
    clock = FakeClock()
    opened: list[Engine] = []

    def open_it(**settings: object) -> Hospital:
        """다시 부르면 껐다 켠 것과 같다. 같은 폴더와 같은 시계를 쓴다."""
        for engine in opened:
            engine.close()
        opened.clear()
        opened.append(open_engine(tmp_path, Settings(**settings), clock))  # type: ignore[arg-type]
        return Hospital(opened[0], clock)

    yield open_it
    for engine in opened:
        engine.close()


@pytest.fixture
def hospital(open_hospital: Callable[..., Hospital]) -> Hospital:
    return open_hospital()
