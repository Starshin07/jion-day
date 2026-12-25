"""이 PC 만의 설정: 자리, 역할, 앉은 사람, 밝기, 미니 창 위치. 환자 정보는 넣지 않는다."""

import json
import logging
import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

from ..core.roles import Role, Station

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LocalSettings:
    station_id: str
    role: Role | None = None  # None 이면 처음 켠 것
    user: str = ""
    seat: str = ""
    theme: str = "dark"
    sound: bool = True
    mini_x: int | None = None
    mini_y: int | None = None

    @property
    def station(self) -> Station:
        return Station(self.station_id, self.seat, self.role or Role.SOLO, self.user)

    @classmethod
    def load(cls, path: Path) -> Self:
        fresh = cls(station_id=uuid4().hex)
        try:
            data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            known = {key: data[key] for key in asdict(fresh) if key in data}
            known["role"] = Role(known["role"]) if known.get("role") else None
            return replace(fresh, **known)
        except FileNotFoundError:
            return fresh
        except (OSError, ValueError, TypeError, AttributeError):
            log.exception("이 PC의 설정을 읽지 못해 처음부터 다시 정합니다")
            return fresh

    def save(self, path: Path) -> None:
        partial = path.with_suffix(".partial")
        try:
            partial.write_text(json.dumps(asdict(self), ensure_ascii=False), encoding="utf-8")
            os.replace(partial, path)
        except OSError:
            log.exception("이 PC의 설정을 저장하지 못했습니다")
