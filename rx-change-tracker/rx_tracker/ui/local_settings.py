"""이 PC 만의 설정: 자리, 역할, 앉은 사람, 보기, 아미스 연결, 단축키. 환자 정보는 넣지 않는다."""

import json
import logging
import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

from ..adapters import DEFAULT
from ..core.roles import Role, Station
from .theme import DARK, THEMES, Theme

log = logging.getLogger(__name__)
SCALES = {1.0: "보통", 1.15: "크게", 1.3: "아주 크게"}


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
    scale: float = 1.0
    full_number: bool = True
    amis: str = DEFAULT
    hotkey: str = ""

    @property
    def station(self) -> Station:
        return Station(self.station_id, self.seat, self.role or Role.SOLO, self.user)

    @property
    def look(self) -> Theme:
        return replace(
            THEMES.get(self.theme, DARK),
            scale=self.scale if self.scale in SCALES else 1.0,
            full_number=self.full_number,
        )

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
