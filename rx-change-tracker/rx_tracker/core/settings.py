"""모든 PC 가 함께 쓰는 값. 보관 기간과 다시 알림 간격은 임시값이며 현장 확인이 필요하다.

검사·사유·직원 이름은 여기 없다. 현장에서 고치는 목록이므로 저장소에 있다 (core/catalog.py).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import timedelta

from .fsm import CLOSED, Status


def _default_overdue_after() -> dict[Status, timedelta]:
    return {status: timedelta(minutes=5) for status in Status if status not in CLOSED}


@dataclass(frozen=True, slots=True)
class Settings:
    patient_no_digits: int = 8

    overdue_after: Mapping[Status, timedelta] = field(default_factory=_default_overdue_after)
    repeat_alert_every: timedelta = timedelta(minutes=5)
    # 이 시간 동안 담당자가 어느 PC 에도 없으면 담당자 알림을 접수대에도 보낸다
    owner_absent_after: timedelta = timedelta(minutes=1)

    # 끝난 건과 백업을 지우는 기준. 진행 중인 건은 자동으로 지우지 않는다
    keep_closed_for: timedelta = timedelta(days=7)
    keep_backups_for: timedelta = timedelta(days=7)
    maintenance_every: timedelta = timedelta(hours=1)

    message_template: str = (
        "[{title}] {patient_no} {patient_name} / {exam_name} / {change} / "
        "사유: {reason} / 검사자: {owner} ({time})"
    )

    # False 이면 아미스에서 감지한 내용을 사람이 확인한 뒤에만 상태를 바꾼다
    auto_apply_signals: bool = False
