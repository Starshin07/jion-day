"""화면에 그대로 보여 줄 수 있는 문장을 담은 오류들."""

from .fsm import STATUS_LABEL
from .model import EntryKind, HistoryEntry, Ticket


class TrackerError(Exception):
    """이 프로그램이 일부러 막은 모든 경우."""


class InvalidInput(TrackerError):
    """빠졌거나 잘못 적은 칸."""


class NotAllowed(TrackerError):
    """지금 상태나 이 PC 의 역할로는 할 수 없는 일."""


class TicketNotFound(TrackerError):
    def __init__(self) -> None:
        super().__init__("이 건을 찾을 수 없습니다. 보관 기간이 지나 지워졌을 수 있습니다.")


class DuplicateTicket(TrackerError):
    """같은 환자, 같은 검사가 이미 진행 중. 화면은 existing 을 열어 준다."""

    def __init__(self, existing: Ticket) -> None:
        super().__init__(
            f"이 환자의 {existing.change.exam_name} 변경 요청이 이미 진행 중입니다. "
            f"({STATUS_LABEL[existing.status]}, 담당 {existing.owner})"
        )
        self.existing = existing


class StaleTicket(TrackerError):
    """내가 보던 사이에 다른 사람이 먼저 바꿨다. 화면은 latest 로 새로 고친다."""

    def __init__(self, latest: Ticket, last: HistoryEntry) -> None:
        if last.kind in (EntryKind.MOVED, EntryKind.UNDONE):
            what = f"'{STATUS_LABEL[latest.status]}'(으)로 바꿨습니다"
        elif last.kind == EntryKind.HANDED_OVER:
            what = f"담당자를 {latest.owner}님으로 바꿨습니다"
        else:
            what = "내용을 고쳤습니다"
        super().__init__(f"이미 {last.actor}님이 {what}. 최신 내용을 확인해 주세요.")
        self.latest = latest


class CatalogConflict(TrackerError):
    """목록에 같은 이름이 있거나, 다른 PC 에서 목록이 먼저 바뀐 경우."""


class StorageError(TrackerError):
    """저장 파일을 열거나 쓸 수 없는 경우."""
