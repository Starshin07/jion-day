"""요청 한 건. 왼쪽부터 상태와 시간, 환자, 검사와 눈, 사유와 메모, 담당자와 단추."""

from functools import partial

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.fsm import TRIGGER_LABEL, Status, Trigger
from ..core.model import PATIENT_STATE_LABEL, AlertKind, ChangeKind, PatientState, Ticket
from ..core.roles import CAN_HAND_OVER, CAN_REQUEST, Role, available_triggers
from ..core.service import AlertView
from . import texts
from .actions import Actions
from .session import Session
from .theme import Theme, alert_color
from .widgets import EyeGlyph, button, label, status_pill

NOTE_LABEL = {Status.REQUESTED: "재요청 사유", Status.REJECTED: "불가 사유", Status.CANCELED: "취소 사유"}


class TicketRow(QFrame):
    def __init__(
        self,
        ticket: Ticket,
        session: Session,
        actions: Actions,
        theme: Theme,
        scale: float,
        alerts: list[AlertView],
    ) -> None:
        super().__init__()
        self.setObjectName("row")
        self.ticket = ticket
        self._session = session
        self._actions = actions
        self._theme = theme
        self._scale = scale
        self._late = session.is_overdue(ticket)
        kinds = [view.alert.kind for view in alerts]
        self._highlight: QColor | None = None
        if kinds:
            # 알림이 겹치면 지연을 앞세운다
            kind = AlertKind.OVERDUE if AlertKind.OVERDUE in kinds else kinds[0]
            self._highlight = QColor(alert_color(theme, kind))
        self._lit = True
        self._compact = False
        self._one_line_width: int | None = None
        self._timer = label("", "timer")
        self._timer.setProperty("late", self._late)
        self._build()
        self.tick()

    @staticmethod
    def fingerprint(ticket: Ticket, session: Session, alerts: list[AlertView]) -> object:
        """이 값이 같으면 다시 그릴 필요가 없다."""
        kinds: tuple[AlertKind, ...] = tuple(view.alert.kind for view in alerts)
        return ticket, session.is_overdue(ticket), kinds

    def tick(self) -> None:
        ticket = self.ticket
        if ticket.closed_at is not None:
            self._timer.setText(texts.clock_time(ticket.closed_at))
        else:
            self._timer.setText(texts.elapsed(self._session.now() - ticket.status_since))

    def pulse(self, lit: bool) -> None:
        if self._highlight is not None and lit != self._lit:
            self._lit = lit
            self.update()

    def flash(self, color: str | None) -> None:
        """찾아온 건을 잠깐 표시한다."""
        self._highlight = QColor(color) if color else None
        self._lit = True
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        color = self._highlight if self._lit else None
        if color is None and self._late:
            color = QColor(self._theme.overdue)
            color.setAlpha(110)
        if color is not None:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(color, 2))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
            painter.end()

    # --- 만들기 --------------------------------------------------------------

    def _build(self) -> None:
        def size(value: float) -> int:
            return round(value * self._scale)

        self._grid = grid = QGridLayout(self)
        grid.setContentsMargins(size(16), size(12), size(12), size(12))
        grid.setHorizontalSpacing(size(18))
        for column, width in enumerate((132, 104, 210, 170)):
            grid.setColumnMinimumWidth(column, size(width))
        grid.setColumnStretch(3, 1)
        self._last = self._buttons()
        columns = (self._status(), self._patient(), self._exam(), self._reason(), self._last)
        for column, content in enumerate(columns):
            grid.addWidget(content, 0, column, Qt.AlignmentFlag.AlignVCenter)

    @property
    def one_line_width(self) -> int:
        """한 줄로 다 보이려면 필요한 폭."""
        if self._one_line_width is None:
            self._one_line_width = self.minimumSizeHint().width()
        return self._one_line_width

    def set_compact(self, compact: bool) -> None:
        """폭이 모자라면 담당자와 단추를 아랫줄로 내린다."""
        if compact == self._compact:
            return
        self._compact = compact
        self._grid.removeWidget(self._last)
        if compact:
            self._grid.addWidget(self._last, 1, 0, 1, 4)
        else:
            self._grid.addWidget(self._last, 0, 4, Qt.AlignmentFlag.AlignVCenter)

    @staticmethod
    def _stack(*widgets: QWidget) -> QWidget:
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        for widget in widgets:
            layout.addWidget(widget)
        return holder

    def _status(self) -> QWidget:
        pills = QWidget()
        line = QHBoxLayout(pills)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(5)
        line.addWidget(status_pill(self.ticket.status, self._theme))
        if self._late:
            line.addWidget(label("지연", "late"))
        line.addStretch(1)
        return self._stack(pills, self._timer)

    def _patient(self) -> QWidget:
        ticket = self.ticket
        widgets = [
            label(texts.patient(ticket), "strong"),
            label(texts.patient_number(ticket, self._theme.full_number), "muted"),
        ]
        if ticket.patient_state != PatientState.WAITING:
            widgets.append(label(f"환자 {PATIENT_STATE_LABEL[ticket.patient_state]}", "muted"))
        return self._stack(*widgets)

    def _exam(self) -> QWidget:
        change = self.ticket.change
        target = label(texts.target(change), "eye", wrap=change.kind != ChangeKind.EYE)
        if change.kind != ChangeKind.EYE or change.eye_after is None:
            target.setObjectName("strong")
            return self._stack(label(change.exam_name, "muted", wrap=True), target)
        target.setStyleSheet(f"color: {self._theme.eye[change.eye_after]};")
        eye = QWidget()
        line = QHBoxLayout(eye)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(9)
        line.addWidget(EyeGlyph(change.eye_after, self._theme, round(46 * self._scale)))
        line.addWidget(target)
        line.addStretch(1)
        return self._stack(label(change.exam_name, "muted", wrap=True), eye)

    def _reason(self) -> QWidget:
        ticket = self.ticket
        widgets = [label(ticket.change.reason, wrap=True)]
        if ticket.status_note:
            name = NOTE_LABEL.get(ticket.status, "사유")
            widgets.append(label(f"{name}: {ticket.status_note}", "note", wrap=True))
        if ticket.memo:
            widgets.append(label(f"메모: {ticket.memo}", "muted", wrap=True))
        return self._stack(*widgets)

    def _buttons(self) -> QWidget:
        ticket, role = self.ticket, self._session.station.role
        line = QWidget()
        layout = QHBoxLayout(line)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        layout.addStretch(1)
        if ticket.is_closed:
            layout.addWidget(button("되돌리기", partial(self._actions.undo, ticket)))
            layout.addWidget(button("기록", partial(self._actions.history, ticket), "quiet"))
        else:
            if ticket.status == Status.RX_CHANGED and role in CAN_REQUEST:
                for box in self._closing_checks():
                    layout.addWidget(box)
            if ticket.status == Status.REQUESTED and role in CAN_REQUEST:
                copied = ticket.message_copied_at is not None
                text = "문구 다시 복사" if copied else "아미스 문구 복사"
                layout.addWidget(button(text, partial(self._actions.copy_message, ticket)))
            for widget in self._moves():
                layout.addWidget(widget)
            layout.addWidget(self._more())
        owner = label(f"담당 {ticket.owner}", "muted")
        owner.setAlignment(Qt.AlignmentFlag.AlignRight)
        return self._stack(owner, line)

    def _moves(self) -> list[QPushButton]:
        """앞으로 나아가는 단추 하나만 도드라지게 한다."""
        ticket, role = self.ticket, self._session.station.role
        triggers = [t for t in available_triggers(role, ticket.status) if t != Trigger.CANCEL]
        # 검사자의 '처방 완료'는 접수대가 못 눌렀을 때만 쓰므로 도드라지게 하지 않는다
        quiet = role == Role.EXAMINER and Trigger.CONFIRM_RX in triggers
        buttons = []
        for index, trigger in enumerate(triggers):
            name = "primary" if index == 0 and not quiet else ""
            move = button(TRIGGER_LABEL[trigger], partial(self._actions.move, ticket, trigger), name)
            if trigger == Trigger.COMPLETE:
                ready = (
                    ticket.result_sent_at is not None
                    and ticket.patient_state != PatientState.WAITING
                )
                move.setEnabled(ready)
                move.setToolTip("" if ready else "결과 전송과 환자 안내를 먼저 체크해 주세요")
            buttons.append(move)
        return buttons[::-1]

    def _closing_checks(self) -> list[QCheckBox]:
        ticket = self.ticket
        sent = QCheckBox("결과 전송")
        sent.setChecked(ticket.result_sent_at is not None)
        sent.clicked.connect(lambda on: self._actions.set_result_sent(ticket, on))
        left = ticket.patient_state == PatientState.LEFT
        guided = QCheckBox("환자 퇴실" if left else "환자 안내")
        guided.setChecked(ticket.patient_state != PatientState.WAITING)
        guided.clicked.connect(
            lambda on: self._actions.set_patient_state(
                ticket, PatientState.GUIDED if on else PatientState.WAITING
            )
        )
        return [sent, guided]

    def _more(self) -> QPushButton:
        ticket, role, act = self.ticket, self._session.station.role, self._actions
        more = button("더보기", lambda: None, "quiet")
        menu = QMenu(more)
        if role in CAN_REQUEST:
            edit = menu.addAction("내용 고치기", partial(act.edit, ticket))
            edit.setEnabled(ticket.status in (Status.REQUESTED, Status.REJECTED))
            if ticket.status != Status.REQUESTED:
                menu.addAction("아미스 문구 복사", partial(act.copy_message, ticket))
        menu.addAction("문구 만들기", partial(act.phrases, ticket))
        menu.addAction("메모", partial(act.memo, ticket))
        if role in CAN_HAND_OVER:
            menu.addAction("담당자 바꾸기", partial(act.hand_over, ticket))
        states = menu.addMenu("환자 상태")
        for state, text in PATIENT_STATE_LABEL.items():
            chosen = states.addAction(text, partial(act.set_patient_state, ticket, state))
            chosen.setCheckable(True)
            chosen.setChecked(state == ticket.patient_state)
        menu.addAction("마지막에 누른 것 되돌리기", partial(act.undo, ticket))
        menu.addAction("기록 보기", partial(act.history, ticket))
        if Trigger.CANCEL in available_triggers(role, ticket.status):
            menu.addSeparator()
            menu.addAction("요청 취소", partial(act.move, ticket, Trigger.CANCEL))
        more.setMenu(menu)
        return more
