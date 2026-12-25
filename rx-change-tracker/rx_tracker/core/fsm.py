"""상태와 상태 이동 규칙. 여기 표에 없는 이동은 모두 금지한다."""

from dataclasses import dataclass
from enum import StrEnum


class Status(StrEnum):
    REQUESTED = "REQUESTED"
    NURSE_NOTIFIED = "NURSE_NOTIFIED"
    RX_CHANGED = "RX_CHANGED"
    SENT = "SENT"
    REJECTED = "REJECTED"
    CANCELED = "CANCELED"


STATUS_LABEL: dict[Status, str] = {
    Status.REQUESTED: "요청대기",
    Status.NURSE_NOTIFIED: "간호사전달",
    Status.RX_CHANGED: "처방완료",
    Status.SENT: "전송완료",
    Status.REJECTED: "변경불가",
    Status.CANCELED: "취소",
}

# '지연경고'는 상태가 아니다. 상태로 만들면 어느 단계에서 늦어졌는지 사라지므로,
# 진행 중인 상태 위에 겹쳐 보이는 표시로만 계산한다 (Settings.overdue_after).
CLOSED: frozenset[Status] = frozenset({Status.SENT, Status.CANCELED})


class Trigger(StrEnum):
    NOTIFY_NURSE = "NOTIFY_NURSE"
    CONFIRM_RX = "CONFIRM_RX"
    COMPLETE = "COMPLETE"
    REJECT = "REJECT"
    REREQUEST = "REREQUEST"
    CANCEL = "CANCEL"


TRIGGER_LABEL: dict[Trigger, str] = {
    Trigger.NOTIFY_NURSE: "간호사 전달 확인",
    Trigger.CONFIRM_RX: "처방 변경 확인",
    Trigger.COMPLETE: "전송·안내 완료",
    Trigger.REJECT: "변경 불가",
    Trigger.REREQUEST: "다시 요청",
    Trigger.CANCEL: "취소",
}


@dataclass(frozen=True, slots=True)
class Transition:
    source: Status
    trigger: Trigger
    target: Status
    needs_reason: bool = False
    # 결과 전송이 체크되고 환자 상태가 '대기 중'이 아니어야 넘어간다
    needs_closing_checks: bool = False


TRANSITIONS: tuple[Transition, ...] = (
    # 정상 흐름
    Transition(Status.REQUESTED, Trigger.NOTIFY_NURSE, Status.NURSE_NOTIFIED),
    Transition(Status.NURSE_NOTIFIED, Trigger.CONFIRM_RX, Status.RX_CHANGED),
    Transition(Status.RX_CHANGED, Trigger.COMPLETE, Status.SENT, needs_closing_checks=True),
    # 중간 전달을 확인하지 못했는데 처방이 이미 바뀐 경우
    Transition(Status.REQUESTED, Trigger.CONFIRM_RX, Status.RX_CHANGED),
    # 변경할 수 없다는 회신
    Transition(Status.REQUESTED, Trigger.REJECT, Status.REJECTED, needs_reason=True),
    Transition(Status.NURSE_NOTIFIED, Trigger.REJECT, Status.REJECTED, needs_reason=True),
    # 다시 요청 (변경불가 뒤, 또는 처방이 잘못 바뀐 경우 - 예: 반대쪽 눈)
    Transition(Status.REJECTED, Trigger.REREQUEST, Status.REQUESTED),
    Transition(Status.RX_CHANGED, Trigger.REREQUEST, Status.REQUESTED, needs_reason=True),
    # 취소. 끝난 건은 취소할 수 없다
    Transition(Status.REQUESTED, Trigger.CANCEL, Status.CANCELED, needs_reason=True),
    Transition(Status.NURSE_NOTIFIED, Trigger.CANCEL, Status.CANCELED, needs_reason=True),
    Transition(Status.RX_CHANGED, Trigger.CANCEL, Status.CANCELED, needs_reason=True),
    Transition(Status.REJECTED, Trigger.CANCEL, Status.CANCELED, needs_reason=True),
)

_BY_KEY = {(t.source, t.trigger): t for t in TRANSITIONS}


def find_transition(source: Status, trigger: Trigger) -> Transition | None:
    return _BY_KEY.get((source, trigger))
