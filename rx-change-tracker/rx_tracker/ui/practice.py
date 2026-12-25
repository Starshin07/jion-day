"""연습. 실제 자료와 완전히 떨어진 저장 폴더와 시계를 쓰고, 끝나면 모두 지운다."""

import shutil
from datetime import datetime, timedelta
from pathlib import Path

from ..adapters.manual import ManualAdapter
from ..adapters.mock import MockAdapter, MockAmis
from ..core.clock import SystemClock
from ..core.ports import AmisAdapter
from ..core.roles import Role
from ..core.settings import Settings
from ..engine import open_engine
from .local_settings import LocalSettings
from .mock_window import MockWindow

NAMES = {Role.EXAMINER: "연습 검사자", Role.RECEPTION: "연습 접수", Role.NURSE: "연습 간호사"}


class PracticeClock:
    """기다리지 않고 지연 알림을 볼 수 있게 앞으로 보낼 수 있는 시계."""

    def __init__(self) -> None:
        self._real = SystemClock()
        self._ahead = timedelta()

    def now(self) -> datetime:
        return self._real.now() + self._ahead

    def skip(self, minutes: int) -> None:
        self._ahead += timedelta(minutes=minutes)


class Practice:
    def __init__(self, folder: Path, settings: Settings, local: LocalSettings) -> None:
        self._folder = folder
        self._local = local
        erase(folder)
        self.clock = PracticeClock()
        self.engine = open_engine(folder, settings, self.clock)
        self.amis = MockAmis(lambda: self.clock.now().date())
        self.window = MockWindow(self.amis, local.look)

    def seat(self, role: Role) -> LocalSettings:
        return LocalSettings(
            station_id=f"practice-{role}",
            role=role,
            user=NAMES[role],
            theme=self._local.theme,
            sound=self._local.sound,
            scale=self._local.scale,
            full_number=self._local.full_number,
        )

    def adapter(self, role: Role | None) -> AmisAdapter:
        return MockAdapter(self.amis) if role == Role.EXAMINER else ManualAdapter()

    def close(self) -> None:
        self.window.finish()
        self.engine.close()
        erase(self._folder)


def erase(folder: Path) -> None:
    shutil.rmtree(folder, ignore_errors=True)
