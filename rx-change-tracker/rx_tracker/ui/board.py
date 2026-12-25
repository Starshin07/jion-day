"""전체 목록과 현황판. 역할에 따라 보이는 묶음과 크기가 다르다."""

from collections.abc import Callable
from dataclasses import replace
from functools import partial

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QColor, QPainter, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QMenu,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..core.errors import TrackerError
from ..core.fsm import Status
from ..core.model import Ticket
from ..core.roles import CAN_MANAGE_CATALOG, CAN_REQUEST, ROLE_LABEL, Role, Station
from ..core.service import AlertView
from ..core.text import clean, match_key
from . import texts
from .actions import Actions
from .row import TicketRow
from .session import Notice, Session
from .theme import Theme, alert_color, style_sheet
from .widgets import Combo, app_icon, button, choice, clear_layout, discard, label, picked

MAX_ALERT_BARS = 4
MINE, OPEN, CLOSED = "mine", "open", "closed"

TABS: dict[Role, tuple[tuple[str, str], ...]] = {
    Role.EXAMINER: ((MINE, "내 담당 건"), (OPEN, "전체"), (CLOSED, "오늘 끝난 건")),
    Role.RECEPTION: ((OPEN, "진행 중"), (CLOSED, "오늘 끝난 건")),
    Role.NURSE: ((OPEN, "변경 대기"), (CLOSED, "오늘 끝난 건")),
    Role.SOLO: ((OPEN, "진행 중"), (CLOSED, "오늘 끝난 건")),
}

EMPTY = {
    MINE: "지금 맡은 건이 없습니다. '새 요청'을 눌러 등록하세요.",
    OPEN: "진행 중인 요청이 없습니다.",
    CLOSED: "오늘 끝난 건이 없습니다.",
}


class AlertBar(QFrame):
    """맨 위에 뜨는 알림 한 줄. '확인'을 누를 때까지 남는다."""

    def __init__(
        self,
        view: AlertView,
        theme: Theme,
        on_show: Callable[[], object] | None,
        on_check: Callable[[], object],
    ) -> None:
        super().__init__()
        self.setObjectName("panel")
        self._color = QColor(alert_color(theme, view.alert.kind))
        self._lit = True
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 8, 8, 8)
        layout.addWidget(label(texts.alert_sentence(view), "strong"), 1)
        if on_show:
            layout.addWidget(button("보기", on_show, "quiet"))
        layout.addWidget(button("확인", on_check))

    def pulse(self, lit: bool) -> None:
        self._lit = lit
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        color = QColor(self._color)
        color.setAlpha(255 if self._lit else 90)
        painter = QPainter(self)
        painter.fillRect(0, 0, 6, self.height(), color)
        painter.end()


class Snack(QFrame):
    """아래에 잠깐 떴다 사라지는 한 줄."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("snack")
        self._line = QHBoxLayout(self)
        self._line.setContentsMargins(16, 9, 10, 9)
        self._line.setSpacing(12)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()
        parent.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize and not self.isHidden():
            self.place()
        return super().eventFilter(watched, event)

    def say(self, notice: Notice, on_undo: Callable[[Ticket], object]) -> None:
        self.hide()  # 떠 있는 채로 내용을 바꾸면 새 단추의 크기가 잡히지 않아 눌리지 않는다
        clear_layout(self._line)
        text = label(notice.text, wrap=len(notice.text) > 60)
        if text.wordWrap():
            text.setMinimumWidth(560)
        self._line.addWidget(text)
        if notice.undo is not None:
            undo = button("되돌리기", partial(on_undo, notice.undo))
            undo.clicked.connect(self.hide)
            self._line.addWidget(undo)
        self.show()
        self.place()
        self.raise_()
        self._timer.start(9000 if notice.problem or notice.undo else 4000)

    def place(self) -> None:
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None:
            self.move((parent.width() - self.width()) // 2, parent.height() - self.height() - 20)


class Board(QMainWindow):
    theme_toggled = Signal()
    mini_wanted = Signal()
    closing = Signal()

    def __init__(self, session: Session, actions: Actions, theme: Theme) -> None:
        super().__init__()
        self._session = session
        self._actions = actions
        self._theme = theme
        self._rows: dict[str, tuple[object, TicketRow]] = {}
        self._bars: list[AlertBar] = []
        self._lit = True
        self.menu = QMenu()  # 앱이 항목을 채운다
        self.may_close = False
        self.setWindowTitle("처방변경 추적")
        self.setWindowIcon(app_icon())
        self.resize(1240, 760)
        self._build()
        self.snack = Snack(self.centralWidget() or self)
        session.refreshed.connect(self.render_all)
        session.station_changed.connect(self.rebuild)
        session.said.connect(self._say)

    # --- 만들기 --------------------------------------------------------------

    @property
    def _scale(self) -> float:
        """검사자가 고른 글자 크기 위에, 간호사 화면은 한 단계 더 크게."""
        return 1.18 if self._session.station.role == Role.NURSE else 1.0

    def _build(self) -> None:
        self._rows.clear()
        self._bars.clear()
        self.setStyleSheet(style_sheet(self._theme, self._scale))
        page = QWidget()
        page.setObjectName("page")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        header = self._header()
        outer.addWidget(header)

        self._alert_area = QVBoxLayout()
        self._alert_area.setContentsMargins(20, 14, 20, 0)
        self._alert_area.setSpacing(6)
        outer.addLayout(self._alert_area)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        holder.setObjectName("scroll")
        self._list = QVBoxLayout(holder)
        self._list.setContentsMargins(20, 14, 20, 70)
        self._list.setSpacing(8)
        self._scroll.setWidget(holder)
        outer.addWidget(self._scroll, 1)
        self.setCentralWidget(page)
        # 글자를 크게 하면 윗줄이 길어진다. 단추가 잘리지 않을 만큼은 넓게 둔다
        self.setMinimumSize(max(980, header.sizeHint().width()), 520)

    def _header(self) -> QWidget:
        role = self._session.station.role
        header = QFrame()
        header.setObjectName("header")
        line = QHBoxLayout(header)
        line.setContentsMargins(20, 10, 14, 10)
        line.setSpacing(6)
        line.addWidget(label("처방변경 추적", "title"))
        if self._session.practice:
            line.addSpacing(8)
            line.addWidget(label("연습", "practice"), 0, Qt.AlignmentFlag.AlignVCenter)
        line.addSpacing(14)
        self.tabs = QButtonGroup(self)
        for key, text in TABS[role]:
            tab = choice(text, "tab")
            tab.setProperty("key", key)
            tab.setProperty("name", text)  # "text" 는 단추에 보이는 글 자체라 쓸 수 없다
            self.tabs.addButton(tab)
            line.addWidget(tab)
        self.tabs.buttons()[0].setChecked(True)
        self.tabs.buttonClicked.connect(lambda: self.render_all())
        line.addStretch(1)

        line.addWidget(button("문구 만들기", self._actions.phrases))
        if role in CAN_MANAGE_CATALOG:
            line.addWidget(button("목록 관리", self._actions.catalog))
        if role in CAN_REQUEST:
            self.new = button("새 요청", self._actions.register, "primary")
            self.new.setShortcut("Ctrl+N")
            self.new.setToolTip("Ctrl+N")
            line.addWidget(self.new)
        line.addSpacing(10)

        self.roles = Combo()
        for option in Role:
            self.roles.addItem(ROLE_LABEL[option], str(option))
        self.roles.setCurrentText(ROLE_LABEL[role])
        self.roles.setToolTip("이 PC의 역할")
        self.roles.activated.connect(lambda: self._change_who())
        line.addWidget(self.roles)

        self.user = Combo()
        self.user.setEditable(True)
        self.user.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.user.setMinimumWidth(110)
        self.user.setToolTip("지금 이 자리에 앉은 사람")
        self.user.addItems(self._session.people())
        self.user.setCurrentText(self._session.station.user)
        self.user.activated.connect(lambda: self._change_who())
        edit = self.user.lineEdit()
        assert edit is not None
        edit.setPlaceholderText("작업자 이름")
        edit.editingFinished.connect(self._change_who)
        line.addWidget(self.user)

        line.addWidget(
            button("밝게" if self._theme.name == "dark" else "어둡게", self.theme_toggled.emit, "quiet")
        )
        menu = button("메뉴", lambda: None, "quiet")
        menu.setMenu(self.menu)
        line.addWidget(menu)
        return header

    def _change_who(self) -> None:
        now = self._session.station
        role = Role(self.roles.currentData())
        user = clean(self.user.currentText())
        if not user:  # 누구인지 모르면 아무것도 누를 수 없으므로 비워 두지 않는다
            self.user.setCurrentText(now.user)
            user = now.user
        if role == now.role and match_key(user) == match_key(now.user):
            return
        # 편집이 끝나는 중에 이 창의 부품을 지우지 않도록 한 박자 뒤에 바꾼다
        station = replace(now, role=role, user=user)
        QTimer.singleShot(0, lambda: self._sit(station))

    def _sit(self, station: Station) -> None:
        if station != self._session.station:
            self._session.change_station(station)

    def rebuild(self) -> None:
        self._build()
        self.snack = Snack(self.centralWidget() or self)
        self.render_all()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.rebuild()

    # --- 그리기 --------------------------------------------------------------

    @property
    def tab(self) -> str:
        return str(picked(self.tabs).property("key"))

    def _visible_open(self) -> list[Ticket]:
        tickets = list(self._session.open_tickets)
        if self._session.station.role == Role.NURSE:
            waiting = (Status.REQUESTED, Status.NURSE_NOTIFIED)
            return [t for t in tickets if t.status in waiting]
        return tickets

    def _closed_today(self) -> list[Ticket]:
        midnight = self._session.now().replace(hour=0, minute=0, second=0, microsecond=0)
        try:
            return self._session.tickets.list_closed(midnight)
        except TrackerError as error:
            self._say(Notice(str(error), problem=True))
            return []

    def _sections(self) -> list[tuple[str, list[Ticket]]]:
        if self.tab == CLOSED:
            return [("", self._closed_today())]
        tickets = self._visible_open()
        if self.tab == MINE:
            tickets = [t for t in tickets if self._session.is_mine(t)]
        late = [t for t in tickets if self._session.is_overdue(t)]
        rest = [t for t in tickets if not self._session.is_overdue(t)]
        requested = [t for t in rest if t.status == Status.REQUESTED]
        others = [t for t in rest if t.status != Status.REQUESTED]
        match self._session.station.role:
            case Role.RECEPTION:
                return [("지연", late), ("요청대기", requested), ("진행 중", others)]
            case Role.NURSE:
                return [("지연", late), ("간호사전달", others), ("요청대기", requested)]
            case _:
                return [("지연", late), ("진행 중", rest)]

    def render_all(self) -> None:
        self._render_tabs()
        self._render_alerts()
        self._render_list()

    def _render_tabs(self) -> None:
        opened = self._visible_open()
        counts = {
            MINE: sum(1 for t in opened if self._session.is_mine(t)),
            OPEN: len(opened),
        }
        for tab in self.tabs.buttons():
            count = counts.get(str(tab.property("key")))
            text = str(tab.property("name"))
            tab.setText(text if count is None else f"{text} {count}")

    def _render_alerts(self) -> None:
        clear_layout(self._alert_area)
        self._bars = []
        if self._session.trouble:
            text = f"아미스를 읽지 못하고 있습니다. {self._session.trouble} 바뀐 것은 단추로 직접 눌러 주세요."
            self._alert_area.addWidget(label(text, "trouble", wrap=True))
        shown = self._session.alerts[:MAX_ALERT_BARS]
        for view in shown:
            ticket = view.ticket
            show = None if ticket.is_closed else partial(self.reveal, ticket)
            check = partial(self._session.acknowledge, ticket.id)
            bar = AlertBar(view, self._theme, show, check)
            self._bars.append(bar)
            self._alert_area.addWidget(bar)
        hidden = len(self._session.alerts) - len(shown)
        if hidden:
            self._alert_area.addWidget(label(f"알림 {hidden}개가 더 있습니다", "muted"))

    def _render_list(self) -> None:
        alerts: dict[str, list[AlertView]] = {}
        for view in self._session.alerts:
            alerts.setdefault(view.ticket.id, []).append(view)

        keep: dict[str, tuple[object, TicketRow]] = {}
        sections = [(title, tickets) for title, tickets in self._sections() if tickets]
        for _, tickets in sections:
            for ticket in tickets:
                mine = alerts.get(ticket.id, [])
                fingerprint = TicketRow.fingerprint(ticket, self._session, mine)
                old = self._rows.get(ticket.id)
                if old is not None and old[0] == fingerprint:
                    keep[ticket.id] = old
                else:
                    row = TicketRow(
                        ticket,
                        self._session,
                        self._actions,
                        self._theme,
                        self._scale * self._theme.scale,
                        mine,
                    )
                    keep[ticket.id] = (fingerprint, row)

        kept_rows = {row for _, row in keep.values()}
        while (item := self._list.takeAt(0)) is not None:
            widget = item.widget()
            if widget is not None and widget not in kept_rows:
                discard(widget)
        self._rows = keep

        if not sections:
            empty = label(EMPTY[self.tab], "muted")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(180)
            self._list.addWidget(empty)
        for title, tickets in sections:
            if title:
                self._list.addWidget(label(f"{title} {len(tickets)}", "section"))
            for ticket in tickets:
                self._list.addWidget(keep[ticket.id][1])
        self._list.addStretch(1)
        self._fit_rows()

    def _fit_rows(self) -> None:
        """한 건이라도 단추가 잘리면 모두 두 줄로 바꾼다. 건마다 모양이 다르면 읽기 어렵다."""
        rows = [row for _, row in self._rows.values()]
        room = self._scroll.width() - 50  # 양옆 여백과 스크롤 막대
        # 두 줄로 바꾸고 나면 잴 수 없으므로 모든 건의 폭을 먼저 잰다
        compact = max((row.one_line_width for row in rows), default=0) > room
        for row in rows:
            row.set_compact(compact)

    def tick(self) -> None:
        for _, row in self._rows.values():
            row.tick()

    def pulse(self, lit: bool) -> None:
        for bar in self._bars:
            bar.pulse(lit)
        for _, row in self._rows.values():
            row.pulse(lit)

    def reveal(self, ticket: Ticket) -> None:
        """그 건이 보이는 탭으로 옮기고, 있는 자리까지 내려간다."""
        if ticket.id not in self._rows:
            wanted = CLOSED if ticket.is_closed else OPEN
            for tab in self.tabs.buttons():
                if tab.property("key") == wanted:
                    tab.setChecked(True)
            self.render_all()
        found = self._rows.get(ticket.id)
        if found is None:
            return
        row = found[1]
        QTimer.singleShot(0, lambda: self._scroll.ensureWidgetVisible(row))
        if not any(view.ticket.id == ticket.id for view in self._session.alerts):
            row.flash(self._theme.text)
            QTimer.singleShot(2500, row, lambda: row.flash(None))

    def _say(self, notice: Notice) -> None:
        self.snack.say(notice, self._actions.undo)
        if notice.show is not None:
            self.reveal(notice.show)

    # --- 창 ------------------------------------------------------------------

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # 창 안쪽의 크기는 이 다음에 정해진다
        QTimer.singleShot(0, self._fit_rows)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            self.mini_wanted.emit()

    def closeEvent(self, event: QCloseEvent) -> None:
        """그냥 닫으면 알림을 못 받는다. 닫아도 되는지는 앱이 정한다."""
        if self.may_close:
            event.accept()
        else:
            event.ignore()
            self.closing.emit()
