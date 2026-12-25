"""프로그램을 켜고, 창과 시계와 소리를 잇는 곳."""

import argparse
import logging
import os
import sys
from dataclasses import replace
from functools import partial
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, QPoint, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QSystemTrayIcon,
)

from ..core.errors import TrackerError
from ..core.events import MaintenanceFailed
from ..core.model import Ticket
from ..core.roles import ROLE_LABEL, Role
from ..core.service import AlertView
from ..core.settings import Settings
from ..core.text import clean
from ..engine import Engine, open_engine
from . import texts
from .actions import Actions
from .board import Board
from .dialogs import Dialog, NoticeDialog
from .local_settings import LocalSettings
from .mini import MiniWindow
from .session import Notice, Session
from .sounds import SoundPlayer
from .theme import DARK, THEMES, Theme, load_font
from .widgets import app_icon, choice, label

log = logging.getLogger(__name__)

NAME = "처방변경 추적"
MINI_ROLES = (Role.EXAMINER, Role.SOLO)


class SetupDialog(Dialog):
    """이 PC 에서 처음 켰을 때 한 번 묻는다."""

    def __init__(self, theme: Theme) -> None:
        super().__init__(NAME, "시작", theme, width=520)
        self.dismiss.setText("끝내기")
        self.body.addWidget(label("이 PC는 누가 쓰나요?", "heading"))
        self.roles = QButtonGroup(self)
        line = QHBoxLayout()
        for role in Role:
            option = choice(ROLE_LABEL[role])
            option.setProperty("role", str(role))
            self.roles.addButton(option)
            line.addWidget(option)
        self.body.addLayout(line)
        self.body.addWidget(
            label("PC 한 대로 시험해 볼 때는 '혼자 사용'을 고르세요. 나중에 바꿀 수 있습니다.", "hint", True)
        )
        self.user = QLineEdit()
        self.user.setPlaceholderText("지금 앉은 사람의 이름")
        self.body.addWidget(self.user)
        self.roles.buttons()[0].setFocus()  # 켜자마자 누른 Enter 로 꺼지지 않게

    @property
    def role(self) -> Role | None:
        checked = self.roles.checkedButton()
        return Role(checked.property("role")) if checked is not None else None

    def missing(self) -> str:
        if self.role is None:
            return "이 PC를 쓰는 사람을 골라 주세요."
        if not clean(self.user.text()):
            self.user.setFocus()
            return "이름을 적어 주세요."
        return ""


class Desk(QObject):
    """자리 하나: 큰 창과 미니 창. practice 는 한 PC 에서 다른 역할을 함께 띄워 보는 연습용이다."""

    def __init__(self, app: "App", local: LocalSettings, practice: bool = False) -> None:
        super().__init__()
        self.app = app
        self.local = local
        self.practice = practice
        theme = THEMES.get(local.theme, DARK)
        engine = app.engine
        self.session = Session(engine.tickets, engine.catalog, local.station)
        self.actions = Actions(self.session, app.settings.patient_no_digits, theme)
        self.board = Board(self.session, self.actions, theme)
        self.mini = MiniWindow(self.session, self.actions, theme)
        self.mini.place(local.mini_x, local.mini_y)
        self.session.rang.connect(self._rang)
        self.session.station_changed.connect(self._station_changed)
        self.board.theme_toggled.connect(self._toggle_theme)
        self.board.closing.connect(self._closing)
        self.board.mini_wanted.connect(self.show_mini)
        self.mini.board_wanted.connect(self.show_board)
        self.mini.moved.connect(self._mini_moved)
        self.menu = self.board.menu
        self.mini.menu = self.menu
        self.menu.aboutToShow.connect(self._fill_menu)
        self._fill_menu()
        self.session.poll()
        self._title()

    # --- 창 ------------------------------------------------------------------

    @property
    def uses_mini(self) -> bool:
        return self.local.role in MINI_ROLES

    def start(self) -> None:
        if self.local.role == Role.EXAMINER:
            self.show_mini()
        else:
            self.show_board()

    def show_board(self, ticket: Ticket | None = None) -> None:
        self.mini.hide()
        self.board.showNormal()
        self.board.raise_()
        self.board.activateWindow()
        if ticket is not None:
            self.board.reveal(ticket)

    def show_mini(self) -> None:
        if self.uses_mini:
            self.board.hide()
            self.mini.show()
            self.mini.raise_()

    def _closing(self) -> None:
        if self.practice:
            # 닫히는 중인 창을 바로 버리면 프로그램이 죽을 수 있어 한 박자 뒤에 치운다
            QTimer.singleShot(0, self._retire)
        elif self.uses_mini:
            self.show_mini()
        else:
            self.app.ask_quit()

    def close(self) -> None:
        self.board.may_close = True
        self.board.close()
        self.mini.close()

    def _retire(self) -> None:
        self.close()
        if self in self.app.desks:
            self.app.desks.remove(self)

    def _title(self) -> None:
        role = ROLE_LABEL[self.session.station.role]
        self.board.setWindowTitle(f"{NAME} - {role}" + (" (연습용 창)" if self.practice else ""))

    def _fill_menu(self) -> None:
        self.menu.clear()
        if self.uses_mini:
            self.menu.addAction("미니 창으로 줄이기", self.show_mini)
        sound = self.menu.addAction("알림 소리", self._toggle_sound)
        sound.setCheckable(True)
        sound.setChecked(self.local.sound)
        if not self.practice:
            practice = self.menu.addMenu("연습용 창 하나 더 열기")
            for role in (Role.EXAMINER, Role.RECEPTION, Role.NURSE):
                practice.addAction(ROLE_LABEL[role], partial(self.app.open_practice, role))
            self.menu.addSeparator()
            self.menu.addAction("프로그램 끝내기", self.app.ask_quit)

    # --- 바뀔 때 -------------------------------------------------------------

    def _keep(self, local: LocalSettings) -> None:
        self.local = local
        if not self.practice:
            local.save(self.app.local_path)

    def _station_changed(self) -> None:
        station = self.session.station
        self._keep(replace(self.local, role=station.role, user=station.user))
        self._title()
        self._fill_menu()

    def _toggle_theme(self) -> None:
        theme = THEMES["light" if self.actions.theme.name == "dark" else "dark"]
        self._keep(replace(self.local, theme=theme.name))
        self.actions.theme = theme
        self.board.set_theme(theme)
        self.mini.set_theme(theme)

    def _toggle_sound(self) -> None:
        self._keep(replace(self.local, sound=not self.local.sound))

    def _mini_moved(self, at: QPoint) -> None:
        self._keep(replace(self.local, mini_x=at.x(), mini_y=at.y()))

    def _rang(self, views: list[AlertView]) -> None:
        if self.local.sound:
            self.app.sounds.play([view.alert.kind for view in views])
        if self.mini.isVisible():
            self.mini.raise_()
        elif not self.board.isActiveWindow():
            # 다른 프로그램을 보고 있을 때만 윈도우 알림을 띄운다
            QApplication.alert(self.board)
            self.app.toast([texts.alert_sentence(view) for view in views], self)


class App(QObject):
    def __init__(self, engine: Engine, data_dir: Path, settings: Settings) -> None:
        super().__init__()
        self.engine = engine
        self.settings = settings
        self.local_path = data_dir / "this-pc.json"
        self.sounds = SoundPlayer(data_dir / "sounds")
        self.desks: list[Desk] = []
        self._lit = True
        self._timers: list[QTimer] = []
        self._quit_dialog: NoticeDialog | None = None
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(NAME)
        self._toast_desk: Desk | None = None
        self.tray.messageClicked.connect(self._toast_clicked)
        self.tray.activated.connect(lambda: self.desks[0].show_board() if self.desks else None)
        engine.bus.subscribe(MaintenanceFailed, lambda event: self._warn(event.message))
        for interval, action in ((1000, self._second), (2000, self._engine_tick), (600, self._pulse)):
            timer = QTimer(self)
            timer.timeout.connect(action)
            timer.start(interval)
            self._timers.append(timer)

    def start(self, local: LocalSettings) -> None:
        desk = Desk(self, local)
        self.desks.append(desk)
        self.tray.setContextMenu(desk.menu)
        self.tray.show()
        desk.start()
        self._engine_tick()
        recovery = self.engine.recovery
        if recovery is not None:
            if recovery.restored_from is not None:
                text = "저장 파일이 망가져 가장 최근 백업으로 되살렸습니다. 빠진 요청이 없는지 확인해 주세요."
            else:
                text = "저장 파일이 망가졌고 쓸 수 있는 백업이 없어 새로 시작합니다."
            desk.show_board()
            desk.session.said.emit(Notice(text, problem=True))

    def open_practice(self, role: Role) -> None:
        first = self.desks[0].local
        names = {Role.EXAMINER: "연습 검사자", Role.RECEPTION: "연습 접수", Role.NURSE: "연습 간호사"}
        local = LocalSettings(
            station_id=f"practice-{role}-{len(self.desks)}",
            role=role,
            user=names[role],
            theme=first.theme,
            sound=False,
        )
        desk = Desk(self, local, practice=True)
        self.desks.append(desk)
        desk.show_board()

    # --- 시계 ----------------------------------------------------------------

    def _second(self) -> None:
        for desk in list(self.desks):
            desk.session.poll()
            desk.board.tick()
            desk.mini.tick()

    def _engine_tick(self) -> None:
        try:
            self.engine.tickets.tick()
        except TrackerError as error:
            self._warn(str(error))

    def _pulse(self) -> None:
        self._lit = not self._lit
        for desk in self.desks:
            desk.board.pulse(self._lit)
            desk.mini.pulse(self._lit)

    # --- 알림과 끝내기 -------------------------------------------------------

    def toast(self, lines: list[str], desk: Desk) -> None:
        self._toast_desk = desk
        self.tray.showMessage(NAME, "\n".join(lines[:3]), app_icon(), 8000)

    def _toast_clicked(self) -> None:
        if self._toast_desk in self.desks and self._toast_desk is not None:
            self._toast_desk.show_board()

    def _warn(self, text: str) -> None:
        log.warning(text)
        for desk in self.desks[:1]:
            desk.session.said.emit(Notice(text, problem=True))

    def ask_quit(self) -> None:
        if self._quit_dialog is not None:
            self._quit_dialog.raise_()
            return
        dialog = NoticeDialog(
            "프로그램을 끝낼까요?",
            "끝내면 이 PC에서 알림을 받을 수 없습니다. 진행 중인 요청은 저장되어 있습니다.",
            "끝내기",
            self.desks[0].actions.theme,
        )
        self._quit_dialog = dialog
        dialog.accepted.connect(self.quit)
        dialog.finished.connect(lambda: setattr(self, "_quit_dialog", None))
        dialog.show()

    def quit(self) -> None:
        for timer in self._timers:
            timer.stop()
        for desk in self.desks:
            desk.close()
        self.tray.hide()
        self.engine.close()
        QApplication.quit()


def default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".local" / "share") / "RxChangeTracker"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=default_data_dir(), help="자료를 둘 폴더")
    data_dir: Path = parser.parse_args().data

    qt = QApplication(sys.argv[:1])
    qt.setApplicationName(NAME)
    qt.setQuitOnLastWindowClosed(False)
    qt.setStyle("Fusion")
    qt.setFont(load_font())
    settings = Settings()
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(data_dir / "running.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(100):
            QMessageBox.information(None, NAME, "이미 켜져 있습니다. 화면 오른쪽 아래 아이콘을 눌러 주세요.")
            return 0
        engine = open_engine(data_dir, settings)
    except (OSError, TrackerError) as error:
        QMessageBox.critical(None, NAME, f"프로그램을 켤 수 없습니다.\n\n{error}")
        return 1

    app = App(engine, data_dir, settings)
    local = LocalSettings.load(app.local_path)
    if local.role is None or not local.user:
        setup = SetupDialog(THEMES.get(local.theme, DARK))

        def begin() -> None:
            chosen = replace(local, role=setup.role, user=clean(setup.user.text()))
            chosen.save(app.local_path)
            app.start(chosen)

        setup.accepted.connect(begin)
        setup.rejected.connect(app.quit)
        setup.show()
    else:
        app.start(local)
    return qt.exec()
