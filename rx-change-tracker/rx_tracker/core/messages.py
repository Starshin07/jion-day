"""아미스에 붙여 넣을 표준 문구."""

import re

from .errors import InvalidInput
from .model import EYE_LABEL, ChangeKind, RxChange, Ticket
DEFAULT_TEMPLATE = (
    "[{제목}] {등록번호} {이름} / {검사} / {변경} / 사유: {사유} / 검사자: {검사자} ({시각})"
)
SLOTS = ("제목", "등록번호", "이름", "검사", "변경", "사유", "검사자", "시각")
# 이것이 빠지면 누구의 무엇을 바꿔 달라는 것인지 알 수 없다
REQUIRED_SLOTS = ("등록번호", "검사", "변경")


def describe_change(change: RxChange) -> str:
    if change.kind == ChangeKind.EYE and change.eye_before and change.eye_after:
        text = f"{EYE_LABEL[change.eye_before]} → {EYE_LABEL[change.eye_after]}"
        return f"{text}, {change.detail}" if change.detail else text
    if change.kind == ChangeKind.EXAM:
        return f"다른 검사로 변경: {change.detail}"
    if change.kind == ChangeKind.REMOVE:
        return f"검사 취소, {change.detail}" if change.detail else "검사 취소"
    return change.detail


def compose_request(ticket: Ticket, template: str, rerequest_reason: str | None = None) -> str:
    """rerequest_reason 이 있으면 재요청 문구가 된다."""
    reason = ticket.change.reason
    if rerequest_reason:
        reason = f"{reason} (재요청: {rerequest_reason})"
    values = {
        "제목": "처방변경 요청" if rerequest_reason is None else "처방변경 재요청",
        "등록번호": ticket.patient_no,
        "이름": ticket.patient_name,
        "검사": ticket.change.exam_name,
        "변경": describe_change(ticket.change),
        "사유": reason,
        "검사자": ticket.owner,
        "시각": (ticket.message_copied_at or ticket.created_at).strftime("%H:%M"),
    }
    text = re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]), template)
    return " ".join(text.split())


def check_template(template: str) -> None:
    used = re.findall(r"\{(.*?)\}", template)
    missing = [slot for slot in REQUIRED_SLOTS if slot not in used]
    if missing:
        names = ", ".join(f"{{{slot}}}" for slot in missing)
        raise InvalidInput(f"문구에 {names} 칸이 있어야 합니다.")
    unknown = [slot for slot in used if slot not in SLOTS]
    if unknown:
        raise InvalidInput(f"{{{unknown[0]}}} 은(는) 쓸 수 없는 칸입니다.")
