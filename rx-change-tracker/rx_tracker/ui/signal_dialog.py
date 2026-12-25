"""아미스에서 처방이 바뀐 것을 본 것 같을 때 묻는 창."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup

from ..core.events import CONCERN_LABEL, Concern
from ..core.fsm import STATUS_LABEL, TRIGGER_LABEL, Trigger
from ..core.model import EYE_LABEL, Ticket
from ..core.ports import AmisSignal
from . import texts
from .dialogs import Dialog, ticket_panel
from .theme import Theme
from .widgets import choice, label


class SignalDialog(Dialog):
    def __init__(
        self,
        signal: AmisSignal,
        candidates: list[Ticket],
        concerns: tuple[Concern, ...],
        theme: Theme,
    ) -> None:
        self.wrong_eye = Concern.WRONG_EYE in concerns
        name = TRIGGER_LABEL[signal.trigger]
        super().__init__("아미스 확인", "확인" if self.wrong_eye else name, theme, width=480)
        # 다른 일을 하는 중에 뜨므로, 치던 Enter 가 이 창으로 들어오지 않게 한다
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._candidates = candidates
        self._group = QButtonGroup(self)

        if self.wrong_eye:
            title = "요청한 눈과 다르게 바뀐 것 같습니다"
        elif signal.trigger == Trigger.CONFIRM_RX:
            title = "처방이 바뀐 것 같습니다"
        else:
            title = f"'{name}'(으)로 보입니다"
        self.body.addWidget(label(title, "heading", wrap=True))
        if len(candidates) == 1:
            self.body.addWidget(ticket_panel(candidates[0], theme))
        else:
            self.body.addWidget(label("어느 요청인지 골라 주세요.", "muted"))
            for ticket in candidates:
                option = choice(
                    f"{texts.patient(ticket)}   {texts.patient_number(ticket, theme.full_number)}   "
                    f"{ticket.change.exam_name}   {texts.target(ticket.change)}   "
                    f"{STATUS_LABEL[ticket.status]}"
                )
                self._group.addButton(option)
                self.body.addWidget(option)
        if signal.raw_text:
            self.body.addWidget(label(f"아미스에서 읽은 내용: {signal.raw_text}", "muted", wrap=True))
        for concern in concerns:
            if concern == Concern.WRONG_EYE:
                wanted = candidates[0].change.eye_after
                asked = EYE_LABEL[wanted] if wanted else "?"
                seen = EYE_LABEL[signal.eye_after] if signal.eye_after else "?"
                text = f"요청은 {asked}인데 아미스에는 {seen}으로 보입니다. 처방을 다시 확인해 주세요."
            else:
                text = CONCERN_LABEL[concern]
            self.body.addWidget(label(text, "note", wrap=True))
        if self.wrong_eye:
            # 틀린 처방을 무심코 완료하지 않도록 이 창에서는 바꾸지 않는다
            self.body.addWidget(
                label("맞게 바뀐 것이라면 목록에서 '처방 완료'를 눌러 주세요.", "hint", wrap=True)
            )
            self.dismiss.hide()
        else:
            self.dismiss.setText("아직 아님")
        self.dismiss.setFocus()

    @property
    def chosen(self) -> Ticket | None:
        if len(self._candidates) == 1:
            return self._candidates[0]
        index = self._group.buttons().index(checked) if (checked := self._group.checkedButton()) else -1
        return self._candidates[index] if index >= 0 else None

    def missing(self) -> str:
        return "" if self.chosen or self.wrong_eye else "어느 요청인지 골라 주세요."
