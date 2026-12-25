"""한 번 더 묻는 창들. 무엇을 하려는지 환자와 눈을 크게 보여 준다."""

from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLayout,
    QLineEdit,
    QListWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.fsm import STATUS_LABEL, TRIGGER_LABEL
from ..core.model import EntryKind, HistoryEntry, Ticket
from ..core.text import clean
from . import texts
from .theme import Theme, style_sheet
from .widgets import Combo, EyeGlyph, FlowLayout, button, label


class Dialog(QDialog):
    """아래에 [닫기] [실행]이 있는 기본 창. Enter 는 실행, Esc 는 닫기."""

    def __init__(self, title: str, action: str, theme: Theme, width: int = 440) -> None:
        super().__init__(None, Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle(title)
        self.setStyleSheet(style_sheet(theme))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.theme = theme
        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        self.problem = label("", "problem", wrap=True)
        self.confirm = button(action, self.submit, "primary")
        self.dismiss = button("닫기", self.reject)
        self.dismiss.setAutoDefault(True)  # '닫기'에 커서가 있을 때의 Enter 는 닫기다
        bottom = QHBoxLayout()
        bottom.addWidget(self.problem, 1)
        bottom.addWidget(self.dismiss)
        bottom.addWidget(self.confirm)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(18)
        outer.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        outer.addStrut(round(width * theme.scale) - 40)
        outer.addLayout(self.body)
        outer.addLayout(bottom)

    def missing(self) -> str:
        """아직 채우지 않은 것. 비어 있으면 실행할 수 있다."""
        return ""

    def submit(self) -> None:
        problem = self.missing()
        self.problem.setText(problem)
        if not problem:
            self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.submit()
        else:
            super().keyPressEvent(event)


def ticket_panel(ticket: Ticket, theme: Theme) -> QWidget:
    """누구의 무엇인지. 모든 확인 창 맨 위에 같은 모양으로 둔다."""
    panel = QFrame()
    panel.setObjectName("panel")
    eye = ticket.change.eye_after
    target = label(texts.target(ticket.change), "big", wrap=True)
    if eye:
        target.setStyleSheet(f"color: {theme.eye[eye]};")
    line = QHBoxLayout()
    line.setSpacing(12)
    if eye:
        line.addWidget(EyeGlyph(eye, theme, round(64 * theme.scale)))
    line.addWidget(target, 1)
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(16, 14, 16, 14)
    number = texts.patient_number(ticket, theme.full_number)
    layout.addWidget(label(f"{texts.patient(ticket)}   {number}", "strong"))
    layout.addWidget(label(ticket.change.exam_name, "muted"))
    layout.addLayout(line)
    return panel


class ConfirmDialog(Dialog):
    def __init__(self, ticket: Ticket, action: str, question: str, theme: Theme) -> None:
        super().__init__(action, action, theme)
        self.body.addWidget(label(question, "heading", wrap=True))
        self.body.addWidget(ticket_panel(ticket, theme))
        self.confirm.setFocus()


class ReasonDialog(Dialog):
    def __init__(
        self,
        ticket: Ticket,
        action: str,
        question: str,
        theme: Theme,
        presets: tuple[str, ...] = (),
        warning: str = "",
        required: bool = True,
    ) -> None:
        super().__init__(action, action, theme)
        self._required = required
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("사유" if required else "사유 (적지 않아도 됩니다)")
        self.body.addWidget(label(question, "heading", wrap=True))
        self.body.addWidget(ticket_panel(ticket, theme))
        if warning:
            self.body.addWidget(label(warning, "note", wrap=True))
        if presets:
            flow = FlowLayout()
            for text in presets:
                flow.addWidget(button(text, partial(self._pick, text), "choice"))
            self.body.addLayout(flow)
        self.body.addWidget(self.edit)
        self.edit.setFocus()

    def _pick(self, text: str) -> None:
        self.edit.setText(texts.toggle_part(self.edit.text(), text))
        self.edit.setFocus()

    @property
    def reason(self) -> str:
        return self.edit.text()

    def missing(self) -> str:
        return "사유를 적어 주세요." if self._required and not clean(self.reason) else ""


class HandOverDialog(Dialog):
    def __init__(self, ticket: Ticket, people: list[str], theme: Theme) -> None:
        super().__init__("담당자 바꾸기", "담당자 바꾸기", theme)
        self.people = Combo()
        self.people.setEditable(True)
        self.people.addItems([name for name in people if name != ticket.owner])
        self.people.setCurrentIndex(-1)
        edit = self.people.lineEdit()
        assert edit is not None
        edit.setPlaceholderText("이름을 고르거나 적어 주세요")
        self.body.addWidget(label("누구에게 넘길까요?", "heading"))
        self.body.addWidget(ticket_panel(ticket, theme))
        self.body.addWidget(label(f"지금 담당: {ticket.owner}", "muted"))
        self.body.addWidget(self.people)
        self.people.setFocus()

    @property
    def new_owner(self) -> str:
        return clean(self.people.currentText())

    def missing(self) -> str:
        return "" if self.new_owner else "새 담당자를 골라 주세요."


def history_line(entry: HistoryEntry) -> str:
    match entry.kind:
        case EntryKind.CREATED:
            what = "등록"
        case EntryKind.MOVED:
            what = TRIGGER_LABEL[entry.trigger] if entry.trigger else ""
        case EntryKind.UNDONE:
            now = f" (지금 {STATUS_LABEL[entry.to_status]})" if entry.to_status else ""
            return f"{texts.clock_time(entry.at)}  {entry.actor}  '{entry.note}' 되돌림{now}"
        case EntryKind.HANDED_OVER:
            what = "담당자"
        case EntryKind.CHECKED:
            what = "체크"
        case EntryKind.EDITED:
            what = "내용 고침"
    note = f": {entry.note}" if entry.note else ""
    return f"{texts.clock_time(entry.at)}  {entry.actor}  {what}{note}"


class HistoryDialog(Dialog):
    def __init__(self, ticket: Ticket, entries: list[HistoryEntry], theme: Theme) -> None:
        super().__init__("기록", "닫기", theme, width=520)
        self.dismiss.hide()
        listing = QListWidget()
        listing.addItems([history_line(entry) for entry in entries])
        listing.setMinimumHeight(220)
        self.body.addWidget(ticket_panel(ticket, theme))
        self.body.addWidget(listing)


class NoticeDialog(Dialog):
    """질문 하나와 설명. 끝내기 확인 등에 쓴다."""

    def __init__(self, title: str, text: str, action: str, theme: Theme) -> None:
        super().__init__(title, action, theme)
        self.body.addWidget(label(title, "heading", wrap=True))
        self.body.addWidget(label(text, "muted", wrap=True))

