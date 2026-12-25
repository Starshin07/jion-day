"""화면이 부르는 단 하나의 창구. Step 1 에서는 약속만 정하고 내용은 Step 2 에서 채운다."""

from .events import EventBus
from .fsm import Status, Trigger
from .model import PatientState, RxChange, Ticket
from .ports import AmisSignal, Clock, TicketRepository
from .settings import Settings


class DuplicateTicket(Exception):
    """같은 환자, 같은 검사가 이미 진행 중. 화면은 existing 을 열어 준다."""

    def __init__(self, existing: Ticket) -> None:
        super().__init__(existing.id)
        self.existing = existing


class TransitionNotAllowed(Exception):
    """상태 이동 표에 없는 이동."""

    def __init__(self, status: Status, trigger: Trigger) -> None:
        super().__init__(f"{status} -> {trigger}")
        self.status = status
        self.trigger = trigger


class RequirementMissing(Exception):
    """사유가 비었거나 마무리 체크가 덜 된 경우."""


class TicketService:
    def __init__(
        self, repository: TicketRepository, bus: EventBus, clock: Clock, settings: Settings
    ) -> None:
        self._repository = repository
        self._bus = bus
        self._clock = clock
        self._settings = settings

    def create(self, patient_no: str, patient_name: str, change: RxChange) -> Ticket:
        """진행 중인 같은 건이 있으면 DuplicateTicket."""
        raise NotImplementedError("Step 2")

    def edit(self, ticket_id: str, change: RxChange) -> Ticket:
        raise NotImplementedError("Step 2")

    def move(self, ticket_id: str, trigger: Trigger, reason: str = "") -> Ticket:
        raise NotImplementedError("Step 2")

    def undo(self, ticket_id: str) -> Ticket:
        """마지막 상태 이동 하나만 되돌린다. 단계 경과 시간도 원래대로 돌아간다."""
        raise NotImplementedError("Step 2")

    def hand_over(self, ticket_ids: list[str], new_owner: str) -> list[Ticket]:
        raise NotImplementedError("Step 2")

    def request_message(self, ticket_id: str) -> str:
        """아미스에 붙여 넣을 문구를 만들고, 복사한 시각을 남긴다."""
        raise NotImplementedError("Step 2")

    def set_result_sent(self, ticket_id: str, sent: bool) -> Ticket:
        raise NotImplementedError("Step 2")

    def set_patient_state(self, ticket_id: str, state: PatientState) -> Ticket:
        raise NotImplementedError("Step 2")

    def is_overdue(self, ticket: Ticket) -> bool:
        raise NotImplementedError("Step 2")

    def tick(self) -> None:
        """주기적으로 불려 지연 알림을 낸다. 저장된 시각으로 계산하므로 껐다 켜도 이어진다."""
        raise NotImplementedError("Step 2")

    def acknowledge(self, ticket_id: str) -> None:
        raise NotImplementedError("Step 2")

    def handle_signal(self, signal: AmisSignal) -> None:
        """정확히 한 건과 맞고 auto_apply_signals 가 켜진 때만 바로 반영, 아니면 SignalNeedsConfirm.

        감지한 눈이 요청한 눈과 다르면 설정과 상관없이 SignalNeedsConfirm.
        """
        raise NotImplementedError("Step 2")
