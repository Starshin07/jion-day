"""부품을 한데 묶는 곳. 중심 PC 의 프로그램이 켜질 때 한 번 부른다."""

from dataclasses import dataclass
from pathlib import Path

from .core.catalog import CatalogService
from .core.clock import SystemClock
from .core.errors import StorageError
from .core.events import EventBus
from .core.ports import Clock
from .core.service import TicketService
from .core.settings import Settings
from .storage.recovery import Recovery, recover_if_damaged
from .storage.sqlite_repository import SqliteRepository


@dataclass(frozen=True, slots=True)
class Engine:
    tickets: TicketService
    catalog: CatalogService
    bus: EventBus
    repository: SqliteRepository
    recovery: Recovery | None  # None 이 아니면 켜질 때 저장 파일을 복구했다

    def close(self) -> None:
        self.repository.close()


def open_engine(
    data_dir: Path, settings: Settings | None = None, clock: Clock | None = None
) -> Engine:
    clock = clock or SystemClock()
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise StorageError(f"자료 폴더를 만들 수 없습니다: {error}") from error
    path, backup_dir = data_dir / "rx.db", data_dir / "backups"
    recovery = recover_if_damaged(path, backup_dir, clock.now())
    repository = SqliteRepository(path, backup_dir)
    bus = EventBus()
    catalog = CatalogService(repository, bus)
    catalog.seed_if_empty()
    return Engine(
        tickets=TicketService(repository, bus, clock, settings or Settings()),
        catalog=catalog,
        bus=bus,
        repository=repository,
        recovery=recovery,
    )
