"""PC 한 대의 신분(자리, 역할, 지금 앉은 사람)과 역할별로 할 수 있는 일."""

from dataclasses import dataclass
from enum import StrEnum

from .fsm import TRANSITIONS, Status, Trigger


class Role(StrEnum):
    EXAMINER = "EXAMINER"
    RECEPTION = "RECEPTION"
    NURSE = "NURSE"
    SOLO = "SOLO"


ROLE_LABEL: dict[Role, str] = {
    Role.EXAMINER: "검사자",
    Role.RECEPTION: "검사실 접수대",
    Role.NURSE: "대표 간호사",
    Role.SOLO: "혼자 사용",
}


@dataclass(frozen=True, slots=True)
class Station:
    """명령을 보낸 PC. user 는 자리에 앉은 사람이 바뀔 때마다 바꾼다."""

    id: str
    name: str  # 방 번호나 자리 이름
    role: Role
    user: str


# 검사자의 CONFIRM_RX, CANCEL 은 기획 표에 없지만 필요하다. 접수대가 못 눌렀을 때
# 검사자가 아미스에서 직접 확인하고 일을 끝내거나, 잘못 등록한 건을 거둘 수 있어야 한다.
ROLE_TRIGGERS: dict[Role, frozenset[Trigger]] = {
    Role.EXAMINER: frozenset(
        {Trigger.CONFIRM_RX, Trigger.COMPLETE, Trigger.REREQUEST, Trigger.CANCEL}
    ),
    Role.RECEPTION: frozenset(
        {Trigger.NOTIFY_NURSE, Trigger.CONFIRM_RX, Trigger.REJECT, Trigger.CANCEL}
    ),
    Role.NURSE: frozenset({Trigger.CONFIRM_RX, Trigger.REJECT}),
    Role.SOLO: frozenset(Trigger),
}

def available_triggers(role: Role, status: Status) -> list[Trigger]:
    """이 역할이 이 상태에서 누를 수 있는 단추. 정상 흐름이 앞에 온다."""
    return [
        t.trigger for t in TRANSITIONS if t.source == status and t.trigger in ROLE_TRIGGERS[role]
    ]


CAN_REQUEST: frozenset[Role] = frozenset({Role.EXAMINER, Role.SOLO})  # 등록, 내용 고치기, 결과 전송 체크
CAN_HAND_OVER: frozenset[Role] = frozenset({Role.EXAMINER, Role.RECEPTION, Role.SOLO})
CAN_MANAGE_CATALOG: frozenset[Role] = frozenset({Role.RECEPTION, Role.SOLO})
