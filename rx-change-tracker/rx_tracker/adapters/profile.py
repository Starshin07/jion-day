"""아미스 화면 정보. 실제 화면을 받으면 이 값만 채운다."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from ..core.fsm import Trigger


class ScreenField(StrEnum):
    PATIENT_NO = "PATIENT_NO"
    PATIENT_NAME = "PATIENT_NAME"
    EXAM_NAME = "EXAM_NAME"
    MESSAGE = "MESSAGE"


@dataclass(frozen=True, slots=True)
class Region:
    """아미스 창 안의 위치. 창 크기에 대한 비율(0~1)이라 모니터 크기가 달라도 쓸 수 있다."""

    left: float
    top: float
    width: float
    height: float


@dataclass(frozen=True, slots=True)
class AmisProfile:
    name: str
    window_title: str  # 아미스 창을 찾는 제목 (정규식)
    regions: Mapping[ScreenField, Region] = field(default_factory=dict)
    # 메시지에 이 글자 모양(정규식)이 보이면 해당 이동을 알린다. 예: CONFIRM_RX -> "변경\\s*완료"
    signal_patterns: Mapping[Trigger, str] = field(default_factory=dict)
