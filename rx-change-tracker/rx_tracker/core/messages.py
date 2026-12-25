"""아미스에 붙여 넣을 표준 문구."""

import re

from .model import EYE_LABEL, ChangeKind, RxChange, Ticket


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
        "title": "처방변경 요청" if rerequest_reason is None else "처방변경 재요청",
        "patient_no": ticket.patient_no,
        "patient_name": ticket.patient_name,
        "exam_name": ticket.change.exam_name,
        "change": describe_change(ticket.change),
        "reason": reason,
        "owner": ticket.owner,
        "time": (ticket.message_copied_at or ticket.created_at).strftime("%H:%M"),
    }
    # 현장에서 고친 문구에 모르는 {칸}이 있어도 멈추지 않고 그대로 둔다
    text = re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]), template)
    return " ".join(text.split())
