"""어떤 일이 생기면 누구에게 알리는지. 30대가 한꺼번에 울리지 않게 관련된 사람만 고른다."""

from .fsm import Status, Trigger
from .model import AlertKind, Audience, Ticket
from .roles import Role, Station
from .text import match_key

_OWNER = frozenset({Audience.OWNER})
_RECEPTION = frozenset({Audience.RECEPTION})
_NURSE = frozenset({Audience.NURSE})

# 지금 단계에서 할 일이 있는 사람에게만 지연을 알린다
OVERDUE_AUDIENCE: dict[Status, frozenset[Audience]] = {
    Status.REQUESTED: _OWNER | _RECEPTION,
    Status.NURSE_NOTIFIED: _OWNER | _RECEPTION | _NURSE,
    Status.RX_CHANGED: _OWNER,
    Status.REJECTED: _OWNER,
}

MOVE_ALERT: dict[Trigger, AlertKind] = {
    Trigger.NOTIFY_NURSE: AlertKind.NURSE_NOTIFIED,
    Trigger.CONFIRM_RX: AlertKind.RX_CHANGED,
    Trigger.REJECT: AlertKind.REJECTED,
    Trigger.REREQUEST: AlertKind.REREQUESTED,
    Trigger.CANCEL: AlertKind.CANCELED,
}


def move_audience(trigger: Trigger, source: Status) -> frozenset[Audience]:
    match trigger:
        case Trigger.NOTIFY_NURSE:
            return _NURSE
        case Trigger.CONFIRM_RX | Trigger.REJECT:
            return _OWNER
        case Trigger.REREQUEST:
            return _RECEPTION
        case Trigger.CANCEL:
            # 취소된 줄 모르고 처방을 계속 바꾸지 않게, 이미 일을 넘겨받은 사람에게도 알린다
            nurse_involved = source in (Status.NURSE_NOTIFIED, Status.RX_CHANGED)
            return _OWNER | _RECEPTION | (_NURSE if nurse_involved else frozenset())
        case Trigger.COMPLETE:
            return frozenset()


def audiences_of(station: Station, ticket: Ticket) -> frozenset[Audience]:
    """이 PC 가 이 건에 대해 받을 알림의 종류."""
    match station.role:
        case Role.EXAMINER:
            is_owner = match_key(station.user) == match_key(ticket.owner)
            return _OWNER if is_owner else frozenset()
        case Role.RECEPTION:
            return _RECEPTION
        case Role.NURSE:
            return _NURSE
        case Role.SOLO:
            return frozenset(Audience)
