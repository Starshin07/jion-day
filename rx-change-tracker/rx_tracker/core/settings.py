"""현장에서 바꿀 수 있는 값. 보관 기간과 다시 알림 간격은 임시값이며 현장 확인이 필요하다."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import timedelta

from .fsm import Status


def _default_overdue_after() -> dict[Status, timedelta]:
    return {
        Status.REQUESTED: timedelta(minutes=5),
        Status.NURSE_NOTIFIED: timedelta(minutes=5),
        Status.RX_CHANGED: timedelta(minutes=5),
        Status.REJECTED: timedelta(minutes=5),
    }


@dataclass(frozen=True, slots=True)
class Settings:
    current_user: str = ""
    staff: tuple[str, ...] = ()
    exam_names: tuple[str, ...] = ("SPECTRALIS OCT", "시야검사")

    overdue_after: Mapping[Status, timedelta] = field(default_factory=_default_overdue_after)
    repeat_alert_every: timedelta = timedelta(minutes=5)

    # 끝난 건과 백업을 지우는 기준. 진행 중인 건은 자동으로 지우지 않는다
    keep_closed_for: timedelta = timedelta(days=7)
    keep_backups_for: timedelta = timedelta(days=7)
    mask_patient_name: bool = True  # 미니 창과 알림에서 이름 가운데를 가린다

    message_template: str = (
        "[처방변경 요청] {patient_no} {patient_name} / {exam_name} / {change} / "
        "사유: {reason} / 검사자: {owner} ({time})"
    )

    adapter: str = "manual"
    # False 이면 아미스에서 감지한 내용을 사람이 확인한 뒤에만 상태를 바꾼다
    auto_apply_signals: bool = False
