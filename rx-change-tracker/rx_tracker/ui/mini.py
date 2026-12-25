"""검사자용 미니 창. 장비 화면 구석에 항상 위로 떠서 가장 급한 한 건만 보여 준다."""

from functools import partial

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QGuiApplication,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLayout,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.model import Ticket
from ..core.roles import Role
from . import texts
from .actions import Actions
from .session import Notice, Session
from .theme import Theme, alert_color, style_sheet
from .widgets import EyeGlyph, app_icon, button, clear_layout, label, status_pill

WIDTH, HEIGHT, MARGIN = 272, 138, 16


class MiniWindow(QWidget):
    board_wanted = Signal(object)  # 보여 줄 Ticket, 없으면 None
    moved = Signal(QPoint)

    def __init__(self, session: Session, actions: Actions, theme: Theme) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        # 검사 중에 갑자기 떠도 장비 프로그램의 입력을 빼앗지 않는다
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("처방변경 추적")
        self.setWindowIcon(app_icon())
        self.menu = QMenu()  # 앱이 항목을 채운다
        self._session = session
        self._actions = actions
        self._theme = theme
        self._lit = True
        self._notice: Notice | None = None
        self._timer = label("", "strong")
        self._shown: Ticket | None = None
        self._grab: QPoint | None = None
        self._dragged = False
        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self._forget_notice)
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(13, 9, 11, 11)
        self._outer.setSpacing(5)
        self.set_theme(theme)
        session.refreshed.connect(self.render_all)
        session.station_changed.connect(self.render_all)
        session.said.connect(self._say)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.setFixedSize(self._px(WIDTH), self._px(HEIGHT))
        self.setStyleSheet(
            style_sheet(theme)
            + f"QPushButton {{ padding: 3px {self._px(7)}px; font-size: {self._px(13)}px; }}"
        )
        self.render_all()

    def _px(self, size: float) -> int:
        return round(size * self._theme.scale)

    # --- 그리기 --------------------------------------------------------------

    @property
    def _mine(self) -> list[Ticket]:
        tickets = self._session.open_tickets
        if self._session.station.role == Role.SOLO:
            return list(tickets)
        return [t for t in tickets if self._session.is_mine(t)]

    def render_all(self) -> None:
        self._clear(self._outer)
        self._timer = label("", "strong")
        self._shown = None
        self._outer.addLayout(self._top())
        if self._notice is not None:
            self._render_notice(self._notice)
        elif self._session.alerts:
            self._render_alert()
        elif self._mine:
            self._render_ticket(self._mine[0])
        else:
            self._outer.addStretch(1)
            self._outer.addWidget(label("지금 맡은 건이 없습니다", "muted"))
            self._outer.addStretch(1)
        for child in self.findChildren(QPushButton):
            child.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tick()
        self.update()

    def _clear(self, layout: QLayout) -> None:
        for index in range(layout.count()):
            item = layout.itemAt(index)
            inner = item.layout() if item is not None else None
            if inner is not None:
                self._clear(inner)
        clear_layout(layout)

    def _top(self) -> QHBoxLayout:
        line = QHBoxLayout()
        line.setSpacing(2)
        if self._session.trouble:
            line.addWidget(label("아미스 끊김", "note"))
        elif self._session.practice:
            line.addWidget(label("연습", "practice"))
        else:
            line.addWidget(label(f"내 담당 {len(self._mine)}건", "section"))
        line.addStretch(1)
        line.addWidget(button("문구", self._actions.phrases, "quiet"))
        line.addWidget(button("새 요청", self._actions.register, "quiet"))
        line.addWidget(button("펼치기", lambda: self.board_wanted.emit(None), "quiet"))
        return line

    def _render_ticket(self, ticket: Ticket) -> None:
        self._shown = ticket
        state = QHBoxLayout()
        state.setSpacing(5)
        state.addWidget(status_pill(ticket.status, self._theme))
        if self._session.is_overdue(ticket):
            state.addWidget(label("지연", "late"))
        state.addStretch(1)
        state.addWidget(self._timer)
        self._outer.addLayout(state)

        what = QHBoxLayout()
        what.setSpacing(8)
        eye = ticket.change.eye_after
        target = label("")
        target.setText(
            target.fontMetrics().elidedText(
                texts.target(ticket.change), Qt.TextElideMode.ElideRight, self._px(200)
            )
        )
        if eye:
            what.addWidget(EyeGlyph(eye, self._theme, self._px(40)))
            target.setStyleSheet(
                f"color: {self._theme.eye[eye]}; font-size: {self._px(19)}px; font-weight: 700;"
            )
        what.addWidget(target)
        what.addStretch(1)
        what.addWidget(label(texts.patient(ticket), "strong"))
        self._outer.addLayout(what)

        exam = label("", "muted")
        exam.setText(
            exam.fontMetrics().elidedText(
                ticket.change.exam_name, Qt.TextElideMode.ElideRight, self._px(WIDTH - 50)
            )
        )
        self._outer.addWidget(exam)

    def _render_alert(self) -> None:
        view = self._session.alerts[0]
        self._shown = None if view.ticket.is_closed else view.ticket
        self._outer.addWidget(label(texts.alert_sentence(view), "strong", wrap=True), 1)
        bottom = QHBoxLayout()
        more = len(self._session.alerts) - 1
        bottom.addWidget(label(f"외 {more}건" if more else "", "muted"))
        bottom.addStretch(1)
        check = button("확인", partial(self._session.acknowledge, view.ticket.id), "primary")
        bottom.addWidget(check)
        self._outer.addLayout(bottom)

    def _render_notice(self, notice: Notice) -> None:
        self._shown = notice.show
        text = label(notice.text, "problem" if notice.problem else "", wrap=True)
        self._outer.addWidget(text, 1)
        if notice.undo is not None:
            bottom = QHBoxLayout()
            bottom.addStretch(1)
            undo = button("되돌리기", partial(self._actions.undo, notice.undo))
            bottom.addWidget(undo)
            self._outer.addLayout(bottom)

    def _say(self, notice: Notice) -> None:
        self._notice = notice
        self._notice_timer.start(7000 if notice.problem or notice.undo else 2500)
        self.render_all()

    def _forget_notice(self) -> None:
        self._notice = None
        self.render_all()

    def tick(self) -> None:
        if self._shown is not None:
            self._timer.setText(texts.elapsed(self._session.now() - self._shown.status_since))

    def pulse(self, lit: bool) -> None:
        if self._session.alerts:
            self._lit = lit
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        theme = self._theme
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(theme.surface))
        color, width = QColor(theme.line), 1
        if self._session.alerts:
            color, width = QColor(alert_color(theme, self._session.alerts[0].alert.kind)), 4
            if not self._lit:
                color.setAlpha(70)
        elif self._shown is not None and self._session.is_overdue(self._shown):
            color, width = QColor(theme.overdue), 2
        painter.setPen(QPen(color, width))
        half = width / 2
        painter.drawRect(QRectF(self.rect()).adjusted(half, half, -half, -half))
        painter.end()

    # --- 위치 ----------------------------------------------------------------

    def place(self, x: int | None, y: int | None) -> None:
        """기억한 자리에 둔다. 모니터가 바뀌어 화면 밖이면 안으로 끌어온다. 처음에는 오른쪽 위."""
        screen = QGuiApplication.primaryScreen()
        if x is not None and y is not None:
            screen = QGuiApplication.screenAt(QPoint(x, y)) or screen
        area = screen.availableGeometry()
        right, bottom = area.right() - self.width() + 1, area.bottom() - self.height() + 1
        if x is None or y is None:
            x, y = right - MARGIN, area.top() + MARGIN
        self.move(max(area.left(), min(x, right)), max(area.top(), min(y, bottom)))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._grab = event.globalPosition().toPoint() - self.pos()
            self._dragged = False

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._grab is None:
            return
        goal = event.globalPosition().toPoint() - self._grab
        if not self._dragged:
            distance = (goal - self.pos()).manhattanLength()
            self._dragged = distance >= QApplication.startDragDistance()
        if self._dragged:
            self.move(goal)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._grab is None:
            return
        self._grab = None
        if self._dragged:
            self.place(self.x(), self.y())
            self.moved.emit(self.pos())
        else:
            self.board_wanted.emit(self._shown)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        self.menu.exec(event.globalPos())
