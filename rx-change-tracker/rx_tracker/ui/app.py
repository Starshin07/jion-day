"""프로그램을 켜고, 창과 시계와 소리를 잇는 곳."""

import argparse
import logging
import os
import shutil
import sys
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QSystemTrayIcon,
)

from .. import trouble_log
from ..adapters import build
from ..core.errors import TrackerError
from ..core.events import MaintenanceFailed, SignalNeedsConfirm
from ..core.fsm import TRIGGER_LABEL
from ..core.model import AlertKind, Ticket
from ..core.ports import AdapterHealth, AmisSignal
from ..core.roles import CAN_MANAGE_CATALOG, CAN_REQUEST, ROLE_LABEL, Role
from ..core.service import AlertView, SignalResult
from ..core.settings import SharedSettings
from ..core.text import clean
from ..engine import Engine, open_engine
from . import texts
from .actions import Actions
from .amis_link import AmisLink
from .board import Board
from .checkup import CheckupDialog, examine, report
from .dialogs import Dialog, NoticeDialog
from .hotkey import COMBOS, Hotkey
from .local_settings import LocalSettings
from .mini import MiniWindow
from .practice import Practice, erase
from .session import Notice, Session
from .settings_dialog import SettingsDialog
from .sounds import SoundPlayer
from .theme import Theme, load_font
from .widgets import app_icon, choice, label

log = logging.getLogger(__name__)

NAME = "처방변경 추적"
LOGS = "logs"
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
    """자리 하나: 큰 창과 미니 창."""

    def __init__(self, app: "App", local: LocalSettings, practice: Practice | None = None) -> None:
        super().__init__()
        self.app = app
        self.local = local
        self.practice = practice
        theme = local.look
        engine = practice.engine if practice else app.engine
        self.session = Session(
            engine.tickets, engine.catalog, local.station, practice=practice is not None
        )
        self.link = AmisLink()
        self.link.arrived.connect(self._signal)
        self.link.health_changed.connect(self._health_changed)
        self.hotkey = Hotkey(lambda: QTimer.singleShot(0, self._hotkey_pressed))
        self.actions = Actions(self.session, theme, self.link.read_patient)
        self._stop_asking = engine.bus.subscribe(SignalNeedsConfirm, self._ask)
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
        self._connect_amis()
        self._use_hotkey()

    # --- 창 ------------------------------------------------------------------

    @property
    def uses_mini(self) -> bool:
        return self.local.role in MINI_ROLES

    def start(self) -> None:
        if self.local.role == Role.EXAMINER:
            self.show_mini()
        else:
            self.show_board()

    def show_again(self) -> None:
        if self.mini.isVisible():
            self.mini.raise_()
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
        if self.uses_mini:
            self.show_mini()
        elif self.practice:
            # 닫히는 중인 창을 바로 버리면 프로그램이 죽을 수 있어 한 박자 뒤에 치운다
            QTimer.singleShot(0, self._retire)
        else:
            self.app.ask_quit()

    def close(self) -> None:
        self._stop_asking()
        self.hotkey.close()
        self.link.close()
        self.actions.close()
        self.board.may_close = True
        self.board.close()
        self.mini.close()

    def _retire(self) -> None:
        self.close()
        if self in self.app.desks:
            self.app.desks.remove(self)

    def _title(self) -> None:
        role = ROLE_LABEL[self.session.station.role]
        self.board.setWindowTitle(f"{NAME} - {role}" + (" (연습)" if self.practice else ""))

    def _fill_menu(self) -> None:
        self.menu.clear()
        if self.uses_mini:
            self.menu.addAction("미니 창으로 줄이기", self.show_mini)
        sound = self.menu.addAction("알림 소리", self._toggle_sound)
        sound.setCheckable(True)
        sound.setChecked(self.local.sound)
        self.menu.addAction("설정", self.open_settings)
        self.menu.addSeparator()
        if self.practice:
            # 누르는 중인 메뉴를 바로 버리지 않게 한 박자 뒤에
            self.menu.addAction("연습 끝내기").triggered.connect(
                self.app.end_practice, Qt.ConnectionType.QueuedConnection
            )
        else:
            self.menu.addAction("연습하기", self.app.open_practice)
            self.menu.addAction("PC 점검", self.open_checkup)
            self.menu.addAction("프로그램 끝내기", self.app.ask_quit)

    def open_checkup(self) -> None:
        dialog = CheckupDialog(
            lambda: examine(self.app.data_dir, self.local.hotkey if self.hotkey.active else ""),
            self.app.log_dir,
            self.actions.theme,
        )
        self.actions.open(dialog, lambda: self._copy_checkup(dialog.text))

    def _copy_checkup(self, text: str) -> None:
        QApplication.clipboard().setText(text)
        self.session.said.emit(Notice("점검 결과를 복사했습니다."))

    # --- 설정 ----------------------------------------------------------------

    def open_settings(self) -> None:
        tickets, station = self.session.tickets, self.session.station
        shared = tickets.settings.shared if station.role in CAN_MANAGE_CATALOG else None
        dialog = SettingsDialog(
            self.local,
            shared,
            lambda kind: self.app.sounds.play([kind]),
            self.actions.theme,
            practice=self.practice is not None,
        )
        self.actions.open(dialog, lambda: self._settings_changed(dialog.local, dialog.shared, shared))

    def _settings_changed(
        self, local: LocalSettings, shared: SharedSettings | None, before: SharedSettings | None
    ) -> None:
        said = Notice("설정을 저장했습니다.")
        if shared is not None and shared != before:
            try:
                self.session.tickets.change_settings(self.session.station, shared)
            except TrackerError as error:
                said = Notice(str(error), problem=True)
        old = self.local
        # 창이 떠 있는 사이 옮긴 미니 창 자리는 그대로 둔다
        self._keep(replace(local, mini_x=old.mini_x, mini_y=old.mini_y))
        if local.look != old.look:
            self._show_look()
        if local.amis != old.amis:
            self._connect_amis()
        self._fill_menu()
        self.session.refresh()
        self.session.said.emit(said)
        if local.hotkey != old.hotkey:
            self._use_hotkey()

    def _show_look(self) -> None:
        theme = self.local.look
        self.actions.theme = theme
        self.board.set_theme(theme)
        self.mini.set_theme(theme)
        self.mini.place(self.local.mini_x, self.local.mini_y)

    # --- 아미스와 단축키 -----------------------------------------------------

    def _connect_amis(self) -> None:
        if self.practice:
            self.link.use(self.practice.adapter(self.local.role))
        else:
            digits = self.session.tickets.settings.patient_no_digits
            self.link.use(build(self.local.amis, QApplication.clipboard().text, digits))

    def _signal(self, signal: AmisSignal) -> None:
        try:
            result = self.session.tickets.handle_signal(self.session.station, signal)
        except TrackerError as error:
            self.session.said.emit(Notice(str(error), problem=True))
            return
        if result == SignalResult.APPLIED:
            self.session.poll()
            same = [t for t in self.session.open_tickets if t.patient_no == signal.patient_no]
            changed = max(same, key=lambda t: t.status_since, default=None)
            name = TRIGGER_LABEL[signal.trigger]
            self.session.said.emit(Notice(f"아미스에서 확인되어 '{name}'로 바꾸었습니다.", undo=changed))

    def _ask(self, event: SignalNeedsConfirm) -> None:
        if event.station_id == self.session.station.id:
            self.actions.ask(event)

    def _health_changed(self, health: AdapterHealth) -> None:
        self.session.set_trouble("" if health.ok else health.message)
        if health.ok:
            self.session.said.emit(Notice("아미스를 다시 읽고 있습니다."))

    def _use_hotkey(self) -> None:
        if self.practice or self.hotkey.use(self.local.hotkey):
            return
        name = COMBOS[self.local.hotkey][0]
        self.session.said.emit(
            Notice(f"단축키 {name}을(를) 쓸 수 없습니다. 설정에서 다른 것을 골라 주세요.", problem=True)
        )

    def _hotkey_pressed(self) -> None:
        if self.session.station.role in CAN_REQUEST:
            self.actions.register()
        else:
            self.actions.phrases()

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
        if self.practice:
            self._connect_amis()

    def _toggle_theme(self) -> None:
        other = "light" if self.actions.theme.name == "dark" else "dark"
        self._keep(replace(self.local, theme=other))
        self._show_look()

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
    surprised = Signal()  # 다른 실행 흐름에서 난 오류도 화면 쪽 차례에 맞춰 알린다

    def __init__(self, engine: Engine, data_dir: Path) -> None:
        super().__init__()
        self.engine = engine
        self.practice: Practice | None = None
        self.data_dir = data_dir
        self.log_dir = data_dir / LOGS
        self._practice_folder = data_dir / "practice"
        erase(self._practice_folder)  # 연습 중에 꺼졌으면 남아 있다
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
        self.surprised.connect(self._tell_surprise)
        trouble_log.on_surprise(self.surprised.emit)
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

    # --- 연습 ----------------------------------------------------------------

    def open_practice(self) -> None:
        if self.practice is None:
            main = self.desks[0]
            try:
                practice = Practice(
                    self._practice_folder, main.session.tickets.settings, main.local
                )
            except TrackerError as error:
                self._warn(str(error))
                return
            self.practice = practice
            practice.window.seat_wanted.connect(self.open_seat)
            practice.window.skipped.connect(self._skip)
            # 닫히는 중인 창을 바로 버리면 프로그램이 죽을 수 있어 한 박자 뒤에 치운다
            practice.window.ended.connect(self.end_practice, Qt.ConnectionType.QueuedConnection)
            practice.window.show()
            self.open_seat(Role.EXAMINER)
        self.practice.window.raise_()
        self.practice.window.activateWindow()

    def open_seat(self, role: Role) -> None:
        """역할마다 창은 하나. 이미 열려 있으면 앞으로 가져온다."""
        if self.practice is None:
            return
        local = self.practice.seat(role)
        for desk in self.desks:
            if desk.practice and desk.local.station_id == local.station_id:
                desk.show_again()
                return
        desk = Desk(self, local, self.practice)
        if self.desks[0].uses_mini:  # 진짜 미니 창을 가리지 않게 그 아래에 둔다
            main = self.desks[0].mini
            desk.mini.place(main.x(), main.y() + main.height() + 12)
        self.desks.append(desk)
        desk.start()

    def _skip(self, minutes: int) -> None:
        if self.practice is None:
            return
        self.practice.clock.skip(minutes)
        self._engine_tick()
        for desk in self.desks:
            if desk.practice:
                desk.session.refresh()

    def end_practice(self) -> None:
        practice, self.practice = self.practice, None
        if practice is None:
            return
        for desk in [desk for desk in self.desks if desk.practice]:
            desk.close()
            self.desks.remove(desk)
        practice.close()

    # --- 시계 ----------------------------------------------------------------

    def _second(self) -> None:
        for desk in list(self.desks):
            desk.link.check()
            desk.session.poll()
            desk.board.tick()
            desk.mini.tick()

    def _engine_tick(self) -> None:
        for engine in (self.engine, *([self.practice.engine] if self.practice else [])):
            try:
                engine.tickets.tick()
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
        self.tray.showMessage(NAME + (" (연습)" if desk.practice else ""), "\n".join(lines[:3]), app_icon(), 8000)

    def _toast_clicked(self) -> None:
        if self._toast_desk in self.desks and self._toast_desk is not None:
            self._toast_desk.show_board()

    def _warn(self, text: str) -> None:
        log.warning(text)
        for desk in self.desks[:1]:
            desk.session.said.emit(Notice(text, problem=True))

    def _tell_surprise(self) -> None:
        text = (
            "예상하지 못한 문제가 생겼습니다. 방금 누른 것이 목록에 반영됐는지 확인해 주세요. "
            "되풀이되면 '메뉴 → PC 점검'을 열어 알려 주세요."
        )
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
        self.end_practice()
        for desk in self.desks:
            desk.close()
        self.tray.hide()
        self.engine.close()
        trouble_log.on_surprise(None)
        log.info("끝냄")
        QApplication.quit()


def default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".local" / "share") / "RxChangeTracker"


def clear_leftovers(unpacked: str | None) -> None:
    """exe 는 켤 때마다 임시 폴더에 풀리고, 강제로 꺼지면 그대로 남는다. 쌓여서 디스크가 차지 않게 치운다."""
    if unpacked is None:  # exe 가 아니라 파이썬으로 켰다
        return
    mine = Path(unpacked)
    for folder in mine.parent.glob("_MEI*"):
        if folder != mine and (folder / "rx_tracker" / "ui" / "fonts").is_dir():
            try:
                folder.rename(folder.with_name(f"rx-old{folder.name}"))  # 쓰는 중이면 윈도우가 막는다
            except OSError:
                continue
    for old in mine.parent.glob("rx-old_MEI*"):
        shutil.rmtree(old, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=default_data_dir(), help="자료를 둘 폴더")
    parser.add_argument("--check", type=Path, help="점검 결과를 이 파일에 쓰고 끝낸다")
    options = parser.parse_args()
    data_dir: Path = options.data
    trouble_log.install(data_dir / LOGS)

    qt = QApplication(sys.argv[:1])
    qt.setApplicationName(NAME)
    qt.setQuitOnLastWindowClosed(False)
    qt.setStyle("Fusion")
    qt.setFont(load_font())
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(data_dir / "running.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(100):
            QMessageBox.information(None, NAME, "이미 켜져 있습니다. 화면 오른쪽 아래 아이콘을 눌러 주세요.")
            return 0
        engine = open_engine(data_dir)
    except (OSError, TrackerError) as error:
        log.critical("켤 수 없음", exc_info=error)
        QMessageBox.critical(None, NAME, f"프로그램을 켤 수 없습니다.\n\n{error}")
        return 1

    clear_leftovers(getattr(sys, "_MEIPASS", None))
    if options.check is not None:
        engine.tickets.tick()
        options.check.write_text(report(examine(data_dir), data_dir / LOGS), encoding="utf-8")
        engine.close()
        return 0

    app = App(engine, data_dir)
    local = LocalSettings.load(app.local_path)
    if local.role is None or not local.user:
        setup = SetupDialog(local.look)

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
