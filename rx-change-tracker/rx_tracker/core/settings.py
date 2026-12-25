"""모든 PC 가 함께 쓰는 값.

검사·사유·직원 이름은 여기 없다. 현장에서 고치는 목록이므로 저장소에 있다 (core/catalog.py).
"""

import json
import logging
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, replace
from datetime import timedelta
from typing import Self

from .errors import InvalidInput
from .fsm import CLOSED, Status
from .messages import DEFAULT_TEMPLATE, check_template
from .text import clean

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class SharedSettings:
    """설정 창에서 고치는 값. 접수대 PC 에서만 고친다."""

    overdue_minutes: int = 5
    repeat_minutes: int = 5
    keep_days: int = 7
    message_template: str = DEFAULT_TEMPLATE
    # False 이면 아미스에서 감지한 내용을 사람이 확인한 뒤에만 상태를 바꾼다
    auto_apply_signals: bool = False

    def checked(self) -> Self:
        for value, most, name in (
            (self.overdue_minutes, 60, "지연으로 보는 시간은 1~60분"),
            (self.repeat_minutes, 60, "다시 알리는 간격은 1~60분"),
            # 환자 정보가 암호화되지 않은 채 남으므로 길게 두지 않는다
            (self.keep_days, 14, "끝난 요청 보관은 1~14일"),
        ):
            if type(value) is not int or not 1 <= value <= most:
                raise InvalidInput(f"{name} 사이여야 합니다.")
        if type(self.auto_apply_signals) is not bool:
            raise InvalidInput("자동 반영은 켜거나 끄는 값이어야 합니다.")
        template = clean(self.message_template)
        check_template(template)
        return replace(self, message_template=template)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> Self | None:
        """읽을 수 없으면 None. 설정이 깨졌다고 프로그램이 멈추면 안 된다."""
        try:
            data = json.loads(text)
            return cls(**{key: data[key] for key in asdict(cls()) if key in data}).checked()
        except (ValueError, TypeError, AttributeError, InvalidInput):
            log.exception("저장된 설정을 읽지 못해 처음 값을 씁니다")
            return None


def _every_open_status(limit: timedelta) -> dict[Status, timedelta]:
    return {status: limit for status in Status if status not in CLOSED}


@dataclass(frozen=True, slots=True)
class Settings:
    patient_no_digits: int = 8

    overdue_after: Mapping[Status, timedelta] = field(
        default_factory=lambda: _every_open_status(timedelta(minutes=5))
    )
    repeat_alert_every: timedelta = timedelta(minutes=5)
    # 이 시간 동안 담당자가 어느 PC 에도 없으면 담당자 알림을 접수대에도 보낸다
    owner_absent_after: timedelta = timedelta(minutes=1)

    # 끝난 건과 백업을 지우는 기준. 진행 중인 건은 자동으로 지우지 않는다
    keep_closed_for: timedelta = timedelta(days=7)
    keep_backups_for: timedelta = timedelta(days=7)
    maintenance_every: timedelta = timedelta(hours=1)

    message_template: str = DEFAULT_TEMPLATE
    auto_apply_signals: bool = False

    @property
    def shared(self) -> SharedSettings:
        return SharedSettings(
            overdue_minutes=int(self.overdue_after[Status.REQUESTED].total_seconds() // 60),
            repeat_minutes=int(self.repeat_alert_every.total_seconds() // 60),
            keep_days=self.keep_closed_for.days,
            message_template=self.message_template,
            auto_apply_signals=self.auto_apply_signals,
        )

    def with_shared(self, shared: SharedSettings) -> Self:
        keep = timedelta(days=shared.keep_days)
        return replace(
            self,
            overdue_after=_every_open_status(timedelta(minutes=shared.overdue_minutes)),
            repeat_alert_every=timedelta(minutes=shared.repeat_minutes),
            keep_closed_for=keep,
            keep_backups_for=keep,
            message_template=shared.message_template,
            auto_apply_signals=shared.auto_apply_signals,
        )
