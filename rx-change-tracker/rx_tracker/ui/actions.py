"""단추를 눌렀을 때 하는 일. 큰 창과 미니 창이 함께 쓴다.

바로 되는 것과 한 번 더 묻는 것의 구분은 여기서만 정한다.
"""

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication

from ..core.errors import TrackerError
from ..core.fsm import STATUS_LABEL, TRIGGER_LABEL, Status, Trigger, find_transition
from ..core.model import PATIENT_STATE_LABEL, PatientState, Ticket
from .catalog_dialog import CatalogDialog
from .dialogs import (
    ConfirmDialog,
    Dialog,
    HandOverDialog,
    HistoryDialog,
    ReasonDialog,
)
from .phrases import MemoDialog, PhraseDialog
from .register import RegisterDialog
from .session import Notice, Session
from .theme import Theme

REASON_PRESETS: dict[Trigger, tuple[str, ...]] = {
    Trigger.REREQUEST: ("반대쪽 눈으로 바뀜", "기존 처방이 남아 있음"),
    Trigger.CANCEL: ("잘못 등록", "환자 귀가", "원래 처방대로 촬영함"),
}


class Actions(QObject):
    def __init__(self, session: Session, digits: int, theme: Theme) -> None:
        super().__init__()
        self.session = session
        self.theme = theme
        self._digits = digits
        self.dialog: Dialog | None = None

    def _open(self, dialog: Dialog, accepted: Callable[[], object]) -> None:
        """한 번에 하나만 연다. 같은 단추를 두 번 눌러도 창이 겹치지 않는다."""
        if self.dialog is not None:
            self.dialog.raise_()
            self.dialog.activateWindow()
            dialog.deleteLater()
            return
        self.dialog = dialog
        dialog.accepted.connect(accepted)
        dialog.finished.connect(lambda: self._closed())
        dialog.show()
        dialog.activateWindow()

    def _closed(self) -> None:
        self.dialog = None

    # --- 등록 ----------------------------------------------------------------

    def register(self) -> None:
        dialog = RegisterDialog(self.session.catalog, self._digits, self.theme)

        def create() -> Ticket:
            return self.session.tickets.create(
                self.session.station, dialog.number.text(), dialog.name.text(), dialog.change
            )

        self._open(dialog, lambda: self.session.act(create, "등록했습니다."))

    def edit(self, ticket: Ticket) -> None:
        dialog = RegisterDialog(self.session.catalog, self._digits, self.theme, editing=ticket)

        def edit() -> Ticket:
            return self.session.tickets.edit(
                self.session.station, ticket.id, ticket.version, dialog.change
            )

        self._open(dialog, lambda: self.session.act(edit, "내용을 고쳤습니다."))

    # --- 상태 이동 -----------------------------------------------------------

    def move(self, ticket: Ticket, trigger: Trigger) -> None:
        name = TRIGGER_LABEL[trigger]
        if trigger == Trigger.NOTIFY_NURSE:
            self._move(ticket, trigger)
        elif trigger == Trigger.CONFIRM_RX:
            confirm = ConfirmDialog(ticket, name, "이대로 처방이 바뀌었나요?", self.theme)
            self._open(confirm, partial(self._move, ticket, trigger))
        elif trigger == Trigger.COMPLETE:
            confirm = ConfirmDialog(ticket, name, "이 환자, 이 눈이 맞나요?", self.theme)
            self._open(confirm, partial(self._move, ticket, trigger))
        else:
            step = find_transition(ticket.status, trigger)
            warning = ""
            if trigger == Trigger.CANCEL and ticket.status == Status.RX_CHANGED:
                warning = "처방은 이미 바뀌었습니다. 아미스 처방을 원래대로 돌려야 하는지 확인해 주세요."
            question = {
                Trigger.REREQUEST: "다시 요청할까요?",
                Trigger.REJECT: "처방을 바꿀 수 없나요?",
                Trigger.CANCEL: "이 요청을 취소할까요?",
            }[trigger]
            dialog = ReasonDialog(
                ticket,
                name if trigger != Trigger.CANCEL else "요청 취소",
                question,
                self.theme,
                REASON_PRESETS.get(trigger, ()),
                warning,
                required=step is None or step.needs_reason,
            )
            self._open(dialog, lambda: self._move(ticket, trigger, dialog.reason))

    def _move(self, ticket: Ticket, trigger: Trigger, reason: str = "") -> None:
        step = find_transition(ticket.status, trigger)
        where = STATUS_LABEL[step.target] if step else ""
        self.session.act(
            lambda: self.session.tickets.move(
                self.session.station, ticket.id, ticket.version, trigger, reason
            ),
            f"'{where}' 상태로 바꿨습니다.",
            undoable=True,
        )

    def undo(self, ticket: Ticket) -> None:
        self.session.act(
            lambda: self.session.tickets.undo(self.session.station, ticket.id, ticket.version),
            "되돌렸습니다.",
        )

    # --- 바로 되는 것 --------------------------------------------------------

    def set_result_sent(self, ticket: Ticket, sent: bool) -> None:
        self.session.act(
            lambda: self.session.tickets.set_result_sent(
                self.session.station, ticket.id, ticket.version, sent
            )
        )

    def set_patient_state(self, ticket: Ticket, state: PatientState) -> None:
        self.session.act(
            lambda: self.session.tickets.set_patient_state(
                self.session.station, ticket.id, ticket.version, state
            ),
            f"환자 상태: {PATIENT_STATE_LABEL[state]}",
        )

    def copy_message(self, ticket: Ticket) -> None:
        def copy() -> Ticket:
            text, latest = self.session.tickets.request_message(self.session.station, ticket.id)
            QGuiApplication.clipboard().setText(text)
            return latest

        self.session.act(copy, "아미스에 붙여 넣을 문구를 복사했습니다.")

    # --- 창을 여는 것 --------------------------------------------------------

    def hand_over(self, ticket: Ticket) -> None:
        dialog = HandOverDialog(ticket, self.session.people(), self.theme)

        def hand_over() -> Ticket:
            return self.session.tickets.hand_over(
                self.session.station, ticket.id, ticket.version, dialog.new_owner
            )

        self._open(
            dialog,
            lambda: self.session.act(hand_over, f"담당자를 {dialog.new_owner}님으로 바꿨습니다."),
        )

    def memo(self, ticket: Ticket) -> None:
        dialog = MemoDialog(self.session.catalog, self.session.station, ticket, self.theme)

        def save() -> Ticket:
            return self.session.tickets.set_memo(
                self.session.station, ticket.id, ticket.version, dialog.memo
            )

        self._open(dialog, lambda: self.session.act(save, "메모를 저장했습니다."))

    def phrases(self, ticket: Ticket | None = None) -> None:
        dialog = PhraseDialog(self.session.catalog, self.session.station, self.theme, ticket)

        def copy() -> None:
            QGuiApplication.clipboard().setText(dialog.text)
            self.session.said.emit(Notice("문구를 복사했습니다. 쓸 곳에 붙여 넣으세요."))

        self._open(dialog, copy)

    def history(self, ticket: Ticket) -> None:
        try:
            entries = self.session.tickets.history(ticket.id)
        except TrackerError as error:
            self.session.said.emit(Notice(str(error), problem=True))
            return
        self._open(HistoryDialog(ticket, entries, self.theme), lambda: None)

    def catalog(self) -> None:
        self._open(
            CatalogDialog(self.session.catalog, self.session.station, self.theme), lambda: None
        )
