"""한 건의 처방 변경 요청(티켓), 기록, 알림, 고르는 목록의 모양."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from .fsm import CLOSED, Status, Trigger


class Eye(StrEnum):
    OU = "OU"
    OD = "OD"
    OS = "OS"


# 좌우 혼동을 막기 위해 화면과 메시지에는 항상 한글과 약어를 함께 쓴다
EYE_LABEL: dict[Eye, str] = {
    Eye.OU: "양안(OU)",
    Eye.OD: "우안(OD)",
    Eye.OS: "좌안(OS)",
}


class ChangeKind(StrEnum):
    EYE = "EYE"
    EXAM = "EXAM"
    REMOVE = "REMOVE"
    OTHER = "OTHER"


CHANGE_KIND_LABEL: dict[ChangeKind, str] = {
    ChangeKind.EYE: "촬영 눈 변경",
    ChangeKind.EXAM: "다른 검사로 변경",
    ChangeKind.REMOVE: "검사 취소",
    ChangeKind.OTHER: "기타",
}


class PatientState(StrEnum):
    WAITING = "WAITING"
    GUIDED = "GUIDED"
    LEFT = "LEFT"


PATIENT_STATE_LABEL: dict[PatientState, str] = {
    PatientState.WAITING: "대기 중",
    PatientState.GUIDED: "안내 완료",
    PatientState.LEFT: "퇴실",
}


@dataclass(frozen=True, slots=True)
class RxChange:
    """무엇을 무엇으로 바꾸는지.

    kind 가 EYE 이면 eye_before, eye_after 가 둘 다 있고 서로 달라야 한다.
    '단안'이라고만 적을 수 없고 반드시 우안/좌안을 고른다.
    kind 가 EXAM, OTHER 이면 detail 에 바꿀 내용을 적어야 한다.
    exam_name 은 목록에 없는 검사도 직접 적을 수 있다.
    """

    exam_name: str
    kind: ChangeKind
    reason: str
    eye_before: Eye | None = None
    eye_after: Eye | None = None
    detail: str = ""


@dataclass(frozen=True, slots=True)
class Ticket:
    id: str
    patient_no: str
    patient_name: str
    change: RxChange
    owner: str  # 지금 이 건을 챙기는 검사자
    status: Status
    status_since: datetime  # 단계별 경과 시간의 기준
    created_at: datetime  # 전체 경과 시간의 기준
    message_copied_at: datetime | None = None
    result_sent_at: datetime | None = None
    patient_state: PatientState = PatientState.WAITING
    status_note: str = ""  # 지금 상태가 된 사유 (변경불가, 재요청, 취소)
    memo: str = ""  # 환자의 현재 위치 등
    closed_at: datetime | None = None
    version: int = 1  # 바뀔 때마다 1씩 늘어난다. 두 사람이 동시에 누른 것을 알아낸다

    @property
    def is_closed(self) -> bool:
        return self.status in CLOSED


class EntryKind(StrEnum):
    CREATED = "CREATED"
    MOVED = "MOVED"
    UNDONE = "UNDONE"
    HANDED_OVER = "HANDED_OVER"
    CHECKED = "CHECKED"
    EDITED = "EDITED"


@dataclass(frozen=True, slots=True)
class HistoryEntry:
    """누가 언제 무엇을 했는지. 추가만 하고 고치지 않는다."""

    ticket_id: str
    at: datetime
    actor: str
    station: str  # 누른 PC
    kind: EntryKind
    trigger: Trigger | None = None
    from_status: Status | None = None
    to_status: Status | None = None
    note: str = ""
    source: str = "manual"  # 사람이 누름: manual, 아미스 감지: 연결 부품 이름
    before: Ticket | None = None  # MOVED 일 때만. 되돌리기에 쓴다


class AlertKind(StrEnum):
    NEW_REQUEST = "NEW_REQUEST"
    EDITED = "EDITED"
    REREQUESTED = "REREQUESTED"
    NURSE_NOTIFIED = "NURSE_NOTIFIED"
    RX_CHANGED = "RX_CHANGED"
    REJECTED = "REJECTED"
    CANCELED = "CANCELED"
    UNDONE = "UNDONE"
    HANDED_OVER = "HANDED_OVER"
    OVERDUE = "OVERDUE"
    OWNER_ABSENT = "OWNER_ABSENT"


class Audience(StrEnum):
    """알림을 받을 사람. 실제로 어느 PC 가 울릴지는 그때 앉아 있는 사람으로 정한다."""

    OWNER = "OWNER"
    RECEPTION = "RECEPTION"
    NURSE = "NURSE"


@dataclass(frozen=True, slots=True)
class Alert:
    """sequence 를 뺀 네 값이 같으면 같은 일에 대한 알림이고, sequence 는 다시 울린 횟수다."""

    ticket_id: str
    kind: AlertKind
    audience: Audience
    status_since: datetime
    sequence: int
    fired_at: datetime
    acked_at: datetime | None = None


class CatalogKind(StrEnum):
    EXAM = "EXAM"
    REASON = "REASON"  # parent_id 가 그 사유를 쓰는 검사
    STAFF = "STAFF"
    PHRASE = "PHRASE"  # 눌러서 문장을 만드는 카드


@dataclass(frozen=True, slots=True)
class CatalogItem:
    """고르는 목록의 한 줄. 지우지 않고 숨긴다."""

    id: int
    kind: CatalogKind
    name: str
    position: int
    hidden: bool = False
    parent_id: int | None = None
