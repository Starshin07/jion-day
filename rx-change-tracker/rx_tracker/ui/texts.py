"""화면에 보이는 문장. 환자 이름은 여기를 거쳐 항상 가운데를 가린다."""

from datetime import datetime, timedelta

from ..core.fsm import STATUS_LABEL
from ..core.messages import describe_change
from ..core.model import EYE_LABEL, AlertKind, ChangeKind, Eye, RxChange, Ticket
from ..core.service import AlertView


def mask_name(name: str) -> str:
    name = name.strip()
    if len(name) <= 1:
        return "*" * len(name)
    if len(name) == 2:
        return f"{name[0]}*"
    return f"{name[0]}{'*' * (len(name) - 2)}{name[-1]}"


def patient(ticket: Ticket) -> str:
    """이름을 적지 않은 건은 등록번호 끝 네 자리로 부른다."""
    return mask_name(ticket.patient_name) or f"번호 …{ticket.patient_no[-4:]}"


def patient_number(ticket: Ticket, full: bool) -> str:
    return ticket.patient_no if full else f"****{ticket.patient_no[-4:]}"


def target(change: RxChange) -> str:
    """바꾼 뒤의 모습만 짧게."""
    if change.kind == ChangeKind.EYE and change.eye_after:
        return EYE_LABEL[change.eye_after]
    return describe_change(change)


def eye_sentence(before: Eye, after: Eye) -> str:
    """좌우를 잘못 골랐으면 바로 알아차리도록, 찍는 눈과 안 찍는 눈을 모두 말한다."""
    other = {Eye.OD: "좌안", Eye.OS: "우안"}
    if after == Eye.OU:
        return f"양안(OU) 촬영 / {other[before]} 추가"
    if before == Eye.OU:
        return f"{EYE_LABEL[after]}만 촬영 / {other[after]} 취소"
    return f"{EYE_LABEL[after]}으로 변경 / {other[after]} 취소"


def elapsed(amount: timedelta) -> str:
    seconds = max(0, int(amount.total_seconds()))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"


def clock_time(at: datetime) -> str:
    return at.strftime("%H:%M")


def ticket_phrases(ticket: Ticket) -> list[str]:
    """이 환자의 내용으로 만든 카드. 이름은 넣지 않는다."""
    return [ticket.patient_no, ticket.change.exam_name, target(ticket.change)]


def drop_last(text: str, phrases: list[str]) -> str:
    """맨 뒤의 카드 하나를 지운다. 카드가 아니면 낱말 하나를 지운다."""
    text = text.rstrip()
    for phrase in sorted(phrases, key=len, reverse=True):
        if text == phrase or text.endswith(f" {phrase}"):
            return text.removesuffix(phrase).rstrip()
    return text.rpartition(" ")[0].rstrip()


def toggle_part(text: str, part: str) -> str:
    """사유 단추를 누르면 더하고, 다시 누르면 뺀다."""
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if part in parts:
        parts.remove(part)
    else:
        parts.append(part)
    return ", ".join(parts)


def alert_sentence(view: AlertView) -> str:
    alert, ticket = view.alert, view.ticket
    name, exam = patient(ticket), ticket.change.exam_name
    full = f"{name} | {exam} | {target(ticket.change)}"
    match alert.kind:
        case AlertKind.NEW_REQUEST:
            return f"새 요청: {full}"
        case AlertKind.NURSE_NOTIFIED:
            return f"변경 대기: {full}"
        case AlertKind.RX_CHANGED:
            return f"처방 완료: {full}"
        case AlertKind.REJECTED:
            return f"변경 불가: {name} (사유 확인)"
        case AlertKind.OVERDUE:
            minutes = int((alert.fired_at - alert.status_since).total_seconds() // 60)
            return f"{minutes}분 지연: {name} | {STATUS_LABEL[ticket.status]}"
        case AlertKind.OWNER_ABSENT:
            return f"담당자 없음: {name} (인계 필요)"
        case AlertKind.REREQUESTED:
            return f"재요청: {name} | {exam} (확인 필요)"
        case AlertKind.CANCELED:
            return f"취소: {name} | {exam} (확인 필요)"
        case AlertKind.UNDONE:
            return f"되돌리기: {name} | {exam} (확인 필요)"
        case AlertKind.EDITED:
            return f"내용 수정: {name} | {exam} (확인 필요)"
        case AlertKind.HANDED_OVER:
            return f"담당자 변경: {name} | {exam} (확인 필요)"
