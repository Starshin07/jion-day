"""한 건의 처방 변경 요청(티켓)과 그 기록의 모양."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from .fsm import Status, Trigger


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
    """

    exam_name: str
    kind: ChangeKind
    reason: str
    eye_before: Eye | None = None
    eye_after: Eye | None = None
    detail: str = ""


@dataclass(frozen=True, slots=True)
class Ticket:
    id: str  # UUID. 나중에 PC 여러 대의 기록을 합쳐도 겹치지 않는다
    patient_no: str
    patient_name: str
    change: RxChange
    owner: str  # 지금 이 건을 챙기는 검사자
    status: Status
    status_since: datetime  # 단계별 경과 시간의 기준
    created_at: datetime  # 전체 경과 시간의 기준
    message_copied_at: datetime | None = None  # None 이면 '메시지 아직 안 보냄' 표시
    result_sent_at: datetime | None = None
    patient_state: PatientState = PatientState.WAITING
    closed_at: datetime | None = None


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
    kind: EntryKind
    trigger: Trigger | None = None
    from_status: Status | None = None
    to_status: Status | None = None
    note: str = ""
    source: str = "manual"  # 사람이 누름: manual, 아미스 감지: 연결 부품 이름


class AlertKind(StrEnum):
    OVERDUE = "OVERDUE"
    RX_CHANGED = "RX_CHANGED"
    REJECTED = "REJECTED"


@dataclass(frozen=True, slots=True)
class Alert:
    """ticket_id + kind + status_since + sequence 가 같으면 같은 알림이다. 두 번 울리지 않는다."""

    ticket_id: str
    kind: AlertKind
    status_since: datetime
    sequence: int  # 확인할 때까지 다시 울린 횟수 (0부터)
    fired_at: datetime
    acked_at: datetime | None = None
