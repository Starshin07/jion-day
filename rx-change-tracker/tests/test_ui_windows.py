"""실제 창을 (보이지 않는 화면에) 띄우고 단추를 눌러 본다."""

import ctypes
import os
from collections.abc import Iterator
from ctypes import wintypes
from pathlib import Path
from threading import Thread

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from .conftest import DESK, KIM, LEE, OCT_RIGHT, FakeClock, Hospital
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QPushButton, QWidget

from rx_tracker import trouble_log
from rx_tracker.adapters.manual import ManualAdapter
from rx_tracker.core.fsm import Status, Trigger
from rx_tracker.core.model import CatalogKind, ChangeKind, Eye, RxChange, Ticket
from rx_tracker.core.ports import AdapterHealth, AmisSignal, PatientHint, SignalHandler
from rx_tracker.core.roles import Role
from rx_tracker.core.settings import SharedSettings
from rx_tracker.ui.app import App, Desk, clear_leftovers
from rx_tracker.ui.catalog_dialog import CatalogDialog
from rx_tracker.ui.checkup import CheckupDialog, examine
from rx_tracker.ui.dialogs import HandOverDialog, ReasonDialog
from rx_tracker.ui.hotkey import Hotkey
from rx_tracker.ui.local_settings import LocalSettings
from rx_tracker.ui.phrases import MemoDialog, PhraseDialog
from rx_tracker.ui.register import RegisterDialog
from rx_tracker.ui.settings_dialog import SettingsDialog
from rx_tracker.ui.signal_dialog import SignalDialog
from rx_tracker.ui.theme import load_font

NO = "12345678"


class Room:
    """한 화면 앞에 앉아 누르고 읽는 사람."""

    def __init__(self, hospital: Hospital, app: App) -> None:
        self.hospital = hospital
        self.clock: FakeClock = hospital.clock
        self.app = app

    def sit(self, role: Role, user: str) -> Desk:
        local = LocalSettings(f"{role}-{user}", role=role, user=user, sound=False)
        desk = Desk(self.app, local)
        self.app.desks.append(desk)
        desk.start()
        return desk

    def second(self, **amount: float) -> None:
        self.clock.forward(**amount)
        self.app._engine_tick()
        self.app._second()
        settle()


def settle() -> None:
    for _ in range(4):  # 창 크기가 바뀌면 안쪽까지 자리를 잡는 데 몇 박자 걸린다
        QTest.qWait(1)
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)  # 치운 부품을 정말로 없앤다


def shown_text(window: QWidget) -> str:
    return "\n".join(w.text() for w in window.findChildren(QLabel) if w.isVisible())


def buttons(window: QWidget, text: str) -> list[QPushButton]:
    return [b for b in window.findChildren(QPushButton) if b.isVisible() and b.text() == text]


def press(window: QWidget, text: str, index: int = 0) -> None:
    found = buttons(window, text)
    assert found, f"'{text}' 단추가 없습니다"
    assert found[index].isEnabled(), f"'{text}' 단추를 누를 수 없습니다"
    QTest.mouseClick(found[index], Qt.MouseButton.LeftButton)
    settle()


@pytest.fixture(scope="session")
def qt() -> QApplication:
    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(["test"])
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(load_font())
    return app


@pytest.fixture
def room(qt: QApplication, hospital: Hospital, tmp_path: Path) -> Iterator[Room]:
    QApplication.clipboard().clear()
    app = App(hospital.engine, tmp_path)
    for timer in app._timers:
        timer.stop()  # 시간은 시험이 직접 흘려보낸다
    yield Room(hospital, app)
    app.end_practice()
    for desk in app.desks:
        if desk.actions.dialog is not None:
            desk.actions.dialog.reject()
        desk.close()
    settle()


def registration(desk: Desk) -> RegisterDialog:
    dialog = desk.actions.dialog
    assert isinstance(dialog, RegisterDialog)
    return dialog


def only_ticket(room: Room) -> Ticket:
    snapshot = room.hospital.tickets.snapshot(DESK)
    assert snapshot is not None
    (ticket,) = snapshot.tickets
    return ticket


# --- 빠른 등록 ---------------------------------------------------------------


def test_register_by_paste_click_and_enter(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    QApplication.clipboard().setText(f" {NO}\r\n")
    press(desk.mini, "새 요청")
    dialog = registration(desk)
    assert dialog.focusWidget() is dialog.number

    QTest.keyClick(dialog.number, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    assert dialog.number.text() == NO
    QTest.mouseClick(dialog.eye_buttons[Eye.OD], Qt.MouseButton.LeftButton)
    assert dialog.sentence.text() == "우안(OD)만 촬영 / 좌안 취소"
    press(dialog, "매체 혼탁")
    QTest.keyClick(dialog.reason, Qt.Key.Key_Return)
    settle()

    ticket = only_ticket(room)
    assert (ticket.patient_no, ticket.owner) == (NO, "김검사")
    assert ticket.change == RxChange("SPECTRALIS OCT", ChangeKind.EYE, "매체 혼탁", Eye.OU, Eye.OD)
    assert desk.actions.dialog is None


def test_copied_number_is_only_suggested(room: Room) -> None:
    """앞 환자의 번호가 남아 있을 수 있으므로 저절로 넣지 않는다."""
    desk = room.sit(Role.EXAMINER, "김검사")
    QApplication.clipboard().setText(NO)
    desk.actions.register()
    dialog = registration(desk)
    assert dialog.number.text() == ""
    press(dialog, f"복사한 번호 {NO} 넣기")
    assert dialog.number.text() == NO


@pytest.mark.parametrize("copied", ["1234567", "123456789", "홍길동", "2026-01-02", ""])
def test_other_copied_text_is_not_suggested(room: Room, copied: str) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    QApplication.clipboard().setText(copied)
    desk.actions.register()
    assert not registration(desk).suggestion.isVisible()


def test_right_eye_is_on_the_left(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    desk.actions.register()
    dialog = registration(desk)
    settle()
    right, left = dialog.eye_buttons[Eye.OD], dialog.eye_buttons[Eye.OS]
    assert right.x() < left.x()
    assert dialog.eye_after is None  # 미리 골라 두지 않는다


def test_missing_parts_are_named_one_by_one(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    desk.actions.register()
    dialog = registration(desk)

    dialog.number.setText("1234567")
    press(dialog, "등록")
    assert dialog.problem.text() == "등록번호는 숫자 8자리입니다. 지금 7자리입니다."
    dialog.number.setText(NO)
    press(dialog, "등록")
    assert dialog.problem.text() == "촬영할 눈을 골라 주세요."
    QTest.mouseClick(dialog.eye_buttons[Eye.OS], Qt.MouseButton.LeftButton)
    press(dialog, "등록")
    assert dialog.problem.text() == "사유를 고르거나 적어 주세요."
    snapshot = room.hospital.tickets.snapshot(DESK)
    assert snapshot is not None and not snapshot.tickets


def test_changing_the_present_eye_drops_an_impossible_choice(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    desk.actions.register()
    dialog = registration(desk)
    QTest.mouseClick(dialog.eye_buttons[Eye.OD], Qt.MouseButton.LeftButton)
    press(dialog, "우안(OD)")  # 지금 처방이 우안
    assert dialog.eye_after is None
    assert not dialog.eye_buttons[Eye.OD].isVisible()
    assert dialog.eye_buttons[Eye.OU].isVisible()


def test_other_kinds_and_typed_exam(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    desk.actions.register()
    dialog = registration(desk)
    dialog.number.setText(NO)
    press(dialog, "직접 입력")
    dialog.exam_name.setText("각막지형도")
    press(dialog, "다른 종류의 변경")
    press(dialog, "다른 검사로 변경")
    dialog.reason.setText("처방 오류")
    press(dialog, "등록")
    assert dialog.problem.text() == "무엇으로 바꾸는지 적어 주세요."
    dialog.detail.setText("안구광학단층")
    press(dialog, "등록")
    change = only_ticket(room).change
    assert (change.exam_name, change.kind, change.detail) == (
        "각막지형도",
        ChangeKind.EXAM,
        "안구광학단층",
    )


def test_duplicate_shows_the_existing_one(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    desk.show_board()
    room.hospital.tickets.create(LEE, NO, "홍길동", OCT_RIGHT)
    desk.session.poll()
    assert "홍*동" not in shown_text(desk.board)  # '내 담당 건'에는 없다
    desk.actions.register()
    dialog = registration(desk)
    dialog.number.setText(NO)
    QTest.mouseClick(dialog.eye_buttons[Eye.OD], Qt.MouseButton.LeftButton)
    dialog.reason.setText("좌안 촬영 불가")
    press(dialog, "등록")
    assert "홍*동" in shown_text(desk.board)
    assert desk.board.snack.isVisible()


def test_edit_keeps_the_patient(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    ticket = room.hospital.tickets.create(KIM, NO, "홍길동", OCT_RIGHT)
    desk.actions.edit(ticket)
    dialog = registration(desk)
    assert not dialog.number.isEnabled()
    assert dialog.eye_after == Eye.OD
    assert dialog.reason.text() == OCT_RIGHT.reason
    QTest.mouseClick(dialog.eye_buttons[Eye.OS], Qt.MouseButton.LeftButton)
    press(dialog, "저장")
    after = only_ticket(room)
    assert after.change.eye_after == Eye.OS
    assert after.patient_name == "홍길동"  # 가린 이름으로 덮어쓰지 않는다


# --- 문구 카드 ---------------------------------------------------------------


def test_phrase_cards_build_a_sentence_to_paste(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    press(desk.mini, "문구")
    dialog = desk.actions.dialog
    assert isinstance(dialog, PhraseDialog)
    for card in ("처방변경", "우안", "처방확인"):
        press(dialog, card)
    assert dialog.text == "처방변경 우안 처방확인"
    press(dialog, "글 하나 지우기")
    press(dialog, "부탁드립니다")
    QTest.keyClick(dialog.pad.edit, Qt.Key.Key_Return)
    settle()
    assert QApplication.clipboard().text() == "처방변경 우안 부탁드립니다"
    assert "복사했습니다" in shown_text(desk.mini)


def test_phrase_card_goes_where_the_cursor_is(room: Room) -> None:
    desk = room.sit(Role.NURSE, "최간호")
    press(desk.board, "문구 만들기")
    dialog = desk.actions.dialog
    assert isinstance(dialog, PhraseDialog)
    dialog.pad.edit.setText("처방변경 부탁드립니다")
    dialog.pad.edit.setCursorPosition(4)
    press(dialog, "좌안")
    assert dialog.text == "처방변경 좌안 부탁드립니다"
    dialog.pad.edit.setSelection(5, 2)
    press(dialog, "우안")
    assert dialog.text == "처방변경 우안 부탁드립니다"
    press(dialog, "글 모두 지우기")
    press(dialog, "복사")
    assert dialog.problem.text() == "복사할 문구가 없습니다."


def test_phrase_window_offers_this_patient(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    desk.actions.phrases(room.hospital.tickets.create(KIM, NO, "홍길동", OCT_RIGHT))
    dialog = desk.actions.dialog
    assert isinstance(dialog, PhraseDialog)
    for card in (NO, "SPECTRALIS OCT", "우안(OD)", "처방확인"):
        press(dialog, card)
    assert dialog.text == f"{NO} SPECTRALIS OCT 우안(OD) 처방확인"
    assert not buttons(dialog, "홍길동")


def test_examiner_adds_a_card_and_uses_it_in_a_memo(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    ticket = room.hospital.request()
    desk.actions.memo(ticket)
    dialog = desk.actions.dialog
    assert isinstance(dialog, MemoDialog)
    press(dialog, "순서, 이름 바꾸기")
    (editor,) = [w for w in QApplication.topLevelWidgets() if isinstance(w, CatalogDialog)]
    assert not buttons(editor, "직원")  # 검사자는 문구 카드만 고친다
    editor.edit.setText("산동 후 재검")
    press(editor, "추가")
    press(editor, "닫기")
    press(dialog, "산동 후 재검")
    press(dialog, "메모 저장")
    assert only_ticket(room).memo == "산동 후 재검"


def test_cards_are_added_one_after_another(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    desk.actions.phrases()
    dialog = desk.actions.dialog
    assert isinstance(dialog, PhraseDialog)
    dialog.pad.put("처방변경")
    press(dialog, "카드 추가")
    for text in ("재촬영", "내일 오전"):
        dialog.pad.new.insert(text)
        QTest.keyClick(dialog.pad.new, Qt.Key.Key_Return)
        settle()
    assert dialog.isVisible()  # Enter 로 창이 닫히거나 복사되지 않는다
    assert dialog.pad.new.hasFocus() and dialog.pad.new.text() == ""
    dialog.pad.new.setText("우안")
    press(dialog, "추가")
    assert "이미" in dialog.pad.note.text() and dialog.pad.new.text() == "우안"
    press(dialog, "추가 마침")
    press(dialog, "내일 오전")
    assert dialog.text == "처방변경 내일 오전"


def test_cards_are_deleted_and_brought_back(room: Room) -> None:
    desk = room.sit(Role.NURSE, "최간호")
    desk.actions.phrases()
    dialog = desk.actions.dialog
    assert isinstance(dialog, PhraseDialog)
    press(dialog, "카드 지우기")
    press(dialog, "✕ 우안")
    press(dialog, "✕ 취소")
    assert dialog.text == ""  # 지우는 중에는 글에 들어가지 않는다
    press(dialog, "방금 지운 '취소' 되살리기")
    press(dialog, "지우기 마침")
    assert not buttons(dialog, "우안") and buttons(dialog, "취소")
    assert not dialog.pad.restore.isVisible()
    names = {card.name for card in room.hospital.catalog.items(CatalogKind.PHRASE, None, True)}
    assert "우안" not in names


def test_card_deleted_on_another_pc_meanwhile(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    desk.actions.phrases()
    dialog = desk.actions.dialog
    assert isinstance(dialog, PhraseDialog)
    press(dialog, "카드 지우기")
    room.hospital.catalog.remove(LEE, room.hospital.catalog.items(CatalogKind.PHRASE)[0].id)
    press(dialog, "✕ 처방변경")
    assert dialog.pad.note.text() and not dialog.pad.restore.isVisible()
    assert not buttons(dialog, "✕ 처방변경")


def test_card_list_deletes_cards(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    press(desk.board, "목록 관리")
    dialog = desk.actions.dialog
    assert isinstance(dialog, CatalogDialog)
    press(dialog, "문구 카드")
    dialog.listing.setCurrentRow(0)
    press(dialog, "지우기")
    assert room.hospital.catalog.items(CatalogKind.PHRASE)[0].name == "우안"
    press(dialog, "검사")
    assert buttons(dialog, "숨기기") and not buttons(dialog, "지우기")


# --- 한 건이 끝날 때까지 -----------------------------------------------------


def test_one_request_across_three_screens(room: Room) -> None:
    examiner = room.sit(Role.EXAMINER, "김검사")
    reception = room.sit(Role.RECEPTION, "박접수")
    nurse = room.sit(Role.NURSE, "최간호")
    assert examiner.mini.isVisible() and not examiner.board.isVisible()
    assert reception.board.isVisible() and not reception.mini.isVisible()

    room.hospital.tickets.create(KIM, NO, "홍길동", OCT_RIGHT)
    room.second(seconds=1)
    assert "새 요청: 홍*동 | SPECTRALIS OCT | 우안(OD)" in shown_text(reception.board)
    assert "새 요청:" not in shown_text(nurse.board)

    press(reception.board, "간호사 전달함")  # 묻지 않고 바로
    assert only_ticket(room).status == Status.NURSE_NOTIFIED
    room.second(seconds=1)
    assert "변경 대기: 홍*동" in shown_text(nurse.board)

    press(nurse.board, "처방 완료")
    dialog = nurse.actions.dialog
    assert dialog is not None
    assert only_ticket(room).status == Status.NURSE_NOTIFIED  # 아직 묻는 중
    for part in ("홍*동", NO, "SPECTRALIS OCT", "우안(OD)"):
        assert part in shown_text(dialog)
    QTest.keyClick(dialog, Qt.Key.Key_Return)
    settle()
    assert only_ticket(room).status == Status.RX_CHANGED

    room.second(seconds=1)
    assert "처방 완료: 홍*동 | SPECTRALIS OCT | 우안(OD)" in shown_text(examiner.mini)
    assert "홍*동" not in shown_text(nurse.board)  # 간호사 화면에서는 끝난 일
    press(examiner.mini, "확인")
    assert "처방 완료:" not in shown_text(examiner.mini)
    assert "처방완료" in shown_text(examiner.mini)

    press(examiner.mini, "펼치기")
    assert examiner.board.isVisible() and not examiner.mini.isVisible()
    assert not buttons(examiner.board, "전송 완료")[0].isEnabled()
    for text in ("결과 전송", "환자 안내"):
        box = next(b for b in examiner.board.findChildren(QWidget) if check_text(b) == text)
        QTest.mouseClick(box, Qt.MouseButton.LeftButton, pos=QPoint(9, box.height() // 2))
        settle()
    press(examiner.board, "전송 완료")
    dialog = examiner.actions.dialog
    assert dialog is not None
    press(dialog, "전송 완료")
    snapshot = room.hospital.tickets.snapshot(DESK)
    assert snapshot is not None and not snapshot.tickets

    press(examiner.board.snack, "되돌리기")
    assert only_ticket(room).status == Status.RX_CHANGED


def check_text(widget: QWidget) -> str:
    return widget.text() if isinstance(widget, QCheckBox) and widget.isVisible() else ""


def test_enter_on_close_does_not_confirm(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    ticket = room.hospital.request()
    desk.actions.move(ticket, Trigger.CONFIRM_RX)
    dialog = desk.actions.dialog
    assert dialog is not None
    dialog.dismiss.setFocus()
    QTest.keyClick(dialog.dismiss, Qt.Key.Key_Return)
    settle()
    assert desk.actions.dialog is None
    assert only_ticket(room).status == Status.REQUESTED


def test_escape_does_not_confirm(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    ticket = room.hospital.request()
    desk.actions.move(ticket, Trigger.CONFIRM_RX)
    assert desk.actions.dialog is not None
    QTest.keyClick(desk.actions.dialog, Qt.Key.Key_Escape)
    settle()
    assert only_ticket(room).status == Status.REQUESTED


def test_reject_needs_a_reason_and_shows_it(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    examiner = room.sit(Role.EXAMINER, "김검사")
    room.hospital.request()
    room.second(seconds=1)
    press(desk.board, "변경불가")
    dialog = desk.actions.dialog
    assert isinstance(dialog, ReasonDialog)
    press(dialog, "변경불가")
    assert dialog.problem.text() == "사유를 적어 주세요."
    QTest.keyClicks(dialog.edit, "ask")
    QTest.keyClick(dialog.edit, Qt.Key.Key_Return)
    settle()
    room.second(seconds=1)
    examiner.show_board()
    assert "불가 사유: ask" in shown_text(examiner.board)


def test_canceling_after_rx_changed_warns_about_amis(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    ticket = room.hospital.request()
    ticket = room.hospital.tickets.move(DESK, ticket.id, ticket.version, Trigger.CONFIRM_RX)
    desk.actions.move(ticket, Trigger.CANCEL)
    assert desk.actions.dialog is not None
    assert "아미스 처방을 원래대로" in shown_text(desk.actions.dialog)


def test_acting_on_an_old_screen_is_refused(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    ticket = room.hospital.request()
    desk.session.poll()
    desk.actions.move(ticket, Trigger.CONFIRM_RX)  # 묻는 창이 떠 있는 사이
    room.hospital.tickets.edit(
        KIM, ticket.id, ticket.version, RxChange("SPECTRALIS OCT", ChangeKind.EYE, "수정", Eye.OU, Eye.OS)
    )
    dialog = desk.actions.dialog
    assert dialog is not None
    press(dialog, "처방 완료")
    assert only_ticket(room).status == Status.REQUESTED
    assert "좌안(OS)" in shown_text(desk.board)
    assert desk.board.snack.isVisible()


def test_hand_over_by_typing_a_name(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    ticket = room.hospital.request()
    desk.actions.hand_over(ticket)
    dialog = desk.actions.dialog
    assert isinstance(dialog, HandOverDialog)
    press(dialog, "담당자 바꾸기")
    assert dialog.problem.text() == "새 담당자를 골라 주세요."
    dialog.people.setEditText("이검사")
    line = dialog.people.lineEdit()
    assert line is not None
    QTest.keyClick(line, Qt.Key.Key_Return)
    settle()
    assert only_ticket(room).owner == "이검사"


def test_second_dialog_does_not_open_over_the_first(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    desk.actions.register()
    first = desk.actions.dialog
    desk.actions.register()
    assert desk.actions.dialog is first


# --- 미니 창과 알림 ----------------------------------------------------------


def test_mini_shows_only_my_most_urgent(room: Room) -> None:
    tickets = room.hospital.tickets
    desk = room.sit(Role.EXAMINER, "김검사")
    tickets.create(LEE, "00000009", "박다른", OCT_RIGHT)
    tickets.create(KIM, NO, "홍길동", OCT_RIGHT)
    room.second(seconds=135)
    text = shown_text(desk.mini)
    for part in ("내 담당 1건", "홍*동", "SPECTRALIS OCT", "우안(OD)", "02:15"):
        assert part in text
    assert "박*른" not in text


def test_overdue_rings_again_until_checked(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    rung: list[int] = []
    desk.session.rang.connect(lambda views: rung.append(len(views)))
    room.hospital.request()
    room.second(minutes=5)
    assert "5분 지연" in shown_text(desk.mini)
    room.second(minutes=1)
    assert rung == [1]
    room.second(minutes=4)
    assert "10분 지연" in shown_text(desk.mini)
    assert rung == [1, 1]
    press(desk.mini, "확인")
    assert "10분 지연" not in shown_text(desk.mini)


def test_mini_click_expands_and_drag_is_remembered(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    start = desk.mini.pos()
    QTest.mousePress(desk.mini, Qt.MouseButton.LeftButton, pos=QPoint(10, 100))
    QTest.mouseMove(desk.mini, QPoint(-90, 160))
    QTest.mouseRelease(desk.mini, Qt.MouseButton.LeftButton, pos=QPoint(10, 100))
    assert desk.mini.pos() != start
    assert not desk.board.isVisible()
    kept = LocalSettings.load(room.app.local_path)
    assert (kept.mini_x, kept.mini_y) == (desk.mini.x(), desk.mini.y())

    QTest.mouseClick(desk.mini, Qt.MouseButton.LeftButton, pos=QPoint(10, 100))
    assert desk.board.isVisible() and not desk.mini.isVisible()
    desk.board.close()
    assert desk.mini.isVisible() and not desk.board.isVisible()


def test_mini_never_ends_up_off_screen(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    desk.mini.place(99999, -99999)
    area = desk.mini.screen().availableGeometry()
    assert area.contains(desk.mini.geometry())


def test_reception_is_asked_before_closing(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    desk.board.close()
    assert desk.board.isVisible()
    dialog = room.app._quit_dialog
    assert dialog is not None and "알림을 받을 수 없습니다" in shown_text(dialog)
    dialog.reject()


# --- 역할과 목록 -------------------------------------------------------------


def test_changing_role_and_person(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    assert not buttons(desk.board, "새 요청")
    desk.board.roles.setCurrentIndex(desk.board.roles.findData(str(Role.EXAMINER)))
    desk.board.user.setCurrentText("이검사")
    desk.board._change_who()
    settle()
    assert (desk.session.station.role, desk.session.station.user) == (Role.EXAMINER, "이검사")
    assert buttons(desk.board, "새 요청")
    assert LocalSettings.load(room.app.local_path).role == Role.EXAMINER

    desk.board.user.setCurrentText("")
    desk.board._change_who()
    settle()
    assert desk.session.station.user == "이검사"


def test_theme_switch_keeps_working(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    room.hospital.request()
    room.second(seconds=1)
    press(desk.board, "밝게")
    assert buttons(desk.board, "어둡게")
    press(desk.board, "간호사 전달함")
    assert only_ticket(room).status == Status.NURSE_NOTIFIED


def test_reception_manages_the_lists(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    press(desk.board, "목록 관리")
    dialog = desk.actions.dialog
    assert isinstance(dialog, CatalogDialog)

    def exams() -> list[str]:
        return [item.name for item in room.hospital.catalog.items(CatalogKind.EXAM)]

    dialog.edit.setText("각막지형도")
    dialog.edit.setFocus()
    QTest.keyClick(dialog.edit, Qt.Key.Key_Return)
    assert exams() == ["SPECTRALIS OCT", "시야검사", "각막지형도"]
    assert dialog.isVisible()  # 이름을 적고 누른 Enter 로 창이 닫히지 않는다

    press(dialog, "위로")
    assert exams() == ["SPECTRALIS OCT", "각막지형도", "시야검사"]
    dialog.edit.setText("시야검사")
    press(dialog, "추가")
    assert dialog.problem.text()
    press(dialog, "숨기기")
    assert exams() == ["SPECTRALIS OCT", "시야검사"]
    press(dialog, "다시 보이기")

    press(dialog, "자주 쓰는 사유")
    dialog.edit.setText("동공 산동 안 됨")
    press(dialog, "추가")
    press(dialog, "직원")
    dialog.edit.setText("한검사")
    press(dialog, "추가")
    press(dialog, "닫기")
    assert "한검사" in desk.session.people()


def test_rebuilt_list_does_not_move_the_cursor_to_another_button(room: Room) -> None:
    """다른 PC 가 바꿔 목록이 다시 그려질 때, 눌러 두려던 자리가 다른 단추로 바뀌면 안 된다."""
    desk = room.sit(Role.RECEPTION, "박접수")
    first = room.hospital.request()
    room.hospital.request(no="00000002")
    room.second(seconds=1)
    desk.board.activateWindow()
    buttons(desk.board, "처방 완료")[0].setFocus()
    room.hospital.tickets.set_memo(KIM, first.id, first.version, "바뀐 메모")
    desk.session.poll()
    settle()
    focused = desk.board.focusWidget()
    assert not isinstance(focused, QPushButton)


def test_thirty_requests_fit_the_board(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    for number in range(30):
        room.hospital.request(no=f"{number:08}")
    room.second(seconds=1)
    assert len(desk.board._rows) == 30
    assert "알림 26개가 더 있습니다" in shown_text(desk.board)
    viewport = desk.board._scroll.viewport().width()
    assert all(row.width() <= viewport for _, row in desk.board._rows.values())


@pytest.mark.parametrize("role", list(Role))
def test_no_button_is_cut_off_at_any_width(room: Room, role: Role) -> None:
    desk = room.sit(role, "김검사")
    tickets = room.hospital.tickets
    long = RxChange("아주 이름이 긴 새 검사 장비", ChangeKind.EXAM, "사유가 길 때 " * 8, detail="다른 긴 검사 이름")
    tickets.create(KIM, "00000001", "", long)
    second = room.hospital.request(no="00000002")
    tickets.move(DESK, second.id, second.version, Trigger.NOTIFY_NURSE)
    third = room.hospital.request(no="00000003")
    tickets.move(DESK, third.id, third.version, Trigger.CONFIRM_RX)
    fourth = room.hospital.request(no="00000004")
    tickets.move(DESK, fourth.id, fourth.version, Trigger.REJECT, "교수님 확인 필요")
    desk.show_board()
    room.second(minutes=6)  # '지연' 표시까지 붙은 가장 넓은 모양
    for width in (1900, 980, 1240, 1100):
        desk.board.resize(width, 700)
        settle()
        viewport = desk.board._scroll.viewport()
        rows = [row for _, row in desk.board._rows.values()]
        assert rows
        for row in rows:
            for item in [*row.findChildren(QPushButton), *row.findChildren(QCheckBox)]:
                if item.isVisible():
                    right = item.mapTo(viewport, QPoint(item.width(), 0)).x()
                    assert right <= viewport.width(), f"{width}: {item.text()}"

    # 창을 다시 넓히면 한 줄로 돌아온다
    desk.board.resize(1900, 700)
    settle()
    assert not any(row._compact for _, row in desk.board._rows.values())


def test_tab_counts_do_not_pile_up(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    for n in range(3):
        room.hospital.request(no=f"{n:08d}")
        room.second(seconds=1)
    assert [tab.text() for tab in desk.board.tabs.buttons()] == ["진행 중 3", "오늘 끝난 건"]


# --- 설정 --------------------------------------------------------------------


def settings_of(desk: Desk) -> SettingsDialog:
    desk.open_settings()
    settle()
    dialog = desk.actions.dialog
    assert isinstance(dialog, SettingsDialog)
    return dialog


def test_this_pc_settings_are_kept(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    room.hospital.request(no=NO)
    small = desk.mini.width()
    dialog = settings_of(desk)
    assert not buttons(dialog, "모든 PC")  # 검사자는 다른 PC 의 설정을 바꾸지 못한다
    press(dialog, "아주 크게")
    press(dialog, "밝게")
    dialog.short_number.setChecked(True)
    dialog.amis.setCurrentIndex(1)
    assert desk.mini.width() == small  # 저장하기 전에는 바뀌지 않는다
    press(dialog, "저장")

    assert desk.mini.width() > small
    assert desk.board.new.sizeHint().height() > 35
    desk.show_board()
    room.second(seconds=1)
    assert "****5678" in shown_text(desk.board) and NO not in shown_text(desk.board)
    saved = LocalSettings.load(room.app.local_path)
    assert (saved.scale, saved.theme, saved.full_number, saved.amis) == (1.3, "light", False, "manual")

    QApplication.clipboard().setText(NO)
    desk.actions.register()
    assert not registration(desk).suggestion.isVisible()  # 직접 입력을 골랐다


def test_closing_settings_changes_nothing(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    before = desk.local
    dialog = settings_of(desk)
    press(dialog, "아주 크게")
    press(dialog, "모든 PC")
    dialog.overdue.setCurrentIndex(0)
    press(dialog, "닫기")
    assert desk.local == before
    assert room.hospital.tickets.settings.shared == SharedSettings()


def test_reception_changes_settings_for_every_pc(room: Room) -> None:
    examiner, desk = room.sit(Role.EXAMINER, "김검사"), room.sit(Role.RECEPTION, "박접수")
    room.hospital.request()
    room.second(minutes=3)
    assert "지연" not in shown_text(examiner.mini)
    dialog = settings_of(desk)
    press(dialog, "모든 PC")
    dialog.overdue.setCurrentIndex(dialog.overdue.findData(3))
    dialog.template.setText("{검사} 바꿔 주세요")
    press(dialog, "저장")
    assert "{등록번호}, {변경}" in dialog.problem.text()
    press(dialog, "처음 문구로")
    dialog.template.end(False)
    press(dialog, "사유")
    assert dialog.preview.text().endswith("좌안 촬영 불가")
    press(dialog, "저장")
    room.second(seconds=1)
    assert room.hospital.tickets.settings.shared.overdue_minutes == 3
    assert "지연" in shown_text(desk.board)


def test_screen_reading_cannot_be_chosen_yet(room: Room) -> None:
    dialog = settings_of(room.sit(Role.EXAMINER, "김검사"))
    model = dialog.amis.model()
    texts = [dialog.amis.itemText(n) for n in range(dialog.amis.count())]
    assert texts[2] == "화면 읽기 (준비 중)"
    usable = [bool(model.flags(model.index(n, 0)) & Qt.ItemFlag.ItemIsEnabled) for n in range(3)]
    assert usable == [True, True, False]


class FakeKeys:
    """윈도우 대신. taken 은 다른 프로그램이 이미 쓰는 글쇠."""

    def __init__(self, taken: int = 0) -> None:
        self.taken = taken
        self.held: list[int] = []

    def register(self, modifiers: int, key: int) -> bool:
        if key == self.taken:
            return False
        self.held.append(key)
        return True

    def unregister(self) -> None:
        self.held.pop()


def windows_message(number: int, which: int) -> wintypes.MSG:
    message = wintypes.MSG()
    message.message, message.wParam = number, which
    return message


def test_hotkey_opens_a_request(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    keys = FakeKeys()
    desk.hotkey = Hotkey(desk._hotkey_pressed, keys)
    dialog = settings_of(desk)
    dialog.hotkey.setCurrentIndex(1)
    press(dialog, "저장")
    assert keys.held == [0x4E]

    def send(kind: bytes, number: int, which: int) -> bool:
        message = windows_message(number, which)
        return desk.hotkey.nativeEventFilter(kind, ctypes.addressof(message))[0]

    assert not send(b"windows_generic_MSG", 0x0100, 1)  # 다른 자판 입력은 건드리지 않는다
    assert not send(b"windows_generic_MSG", 0x0312, 7)
    assert not send(b"xcb_generic_event_t", 0x0312, 1)
    assert desk.actions.dialog is None
    assert send(b"windows_generic_MSG", 0x0312, 1)
    registration(desk).reject()
    desk.close()
    assert keys.held == []


def test_hotkey_taken_by_another_program_is_told(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    desk.hotkey = Hotkey(desk._hotkey_pressed, FakeKeys(taken=0x4E))
    dialog = settings_of(desk)
    dialog.hotkey.setCurrentIndex(1)
    press(dialog, "저장")
    assert "Ctrl + Alt + N을(를) 쓸 수 없습니다" in shown_text(desk.board)


# --- 연습과 아미스 -----------------------------------------------------------


class Drill:
    """연습을 켜고 가짜 아미스에서 환자 하나를 등록한 상태."""

    def __init__(self, room: Room) -> None:
        self.room = room
        self.main = room.sit(Role.SOLO, "김검사")
        room.app.open_practice()
        settle()
        assert room.app.practice is not None
        self.practice = room.app.practice
        self.amis = self.practice.window
        self.examiner = room.app.desks[-1]

    def register(self, eye: Eye = Eye.OD) -> None:
        self.examiner.actions.register()
        dialog = registration(self.examiner)
        assert dialog.number.text() == ""
        press(dialog, "아미스에 열린 환자 가*습 99000001 SPECTRALIS OCT 넣기")
        QTest.mouseClick(dialog.eye_buttons[eye], Qt.MouseButton.LeftButton)
        press(dialog, "매체 혼탁")
        press(dialog, "등록")

    @property
    def status(self) -> Status:
        (ticket,) = self.practice.engine.repository.list_open()
        return ticket.status

    @property
    def asked(self) -> SignalDialog | None:
        dialog = self.examiner.actions.dialog
        assert dialog is None or isinstance(dialog, SignalDialog)
        return dialog


@pytest.fixture
def drill(room: Room) -> Drill:
    return Drill(room)


def test_practice_from_request_to_change(drill: Drill) -> None:
    drill.register()
    press(drill.amis, "처방목록 다시 조회")
    assert drill.asked is None  # 아직 바뀌지 않았다
    press(drill.amis, "우안(OD)으로")
    press(drill.amis, "처방목록 다시 조회")
    dialog = drill.asked
    assert dialog is not None and "연습" in dialog.windowTitle()
    assert "처방이 바뀐 것 같습니다" in shown_text(dialog)
    assert drill.status == Status.REQUESTED  # 묻기만 하고 바꾸지 않는다
    press(dialog, "처방 완료")
    assert drill.status == Status.RX_CHANGED
    press(drill.amis, "처방목록 다시 조회")
    assert drill.asked is None


def test_not_yet_is_not_asked_again(drill: Drill) -> None:
    drill.register()
    press(drill.amis, "우안(OD)으로")
    press(drill.amis, "처방목록 다시 조회")
    assert drill.asked is not None
    press(drill.asked, "아직 아님")
    press(drill.amis, "처방목록 다시 조회")
    assert drill.asked is None and drill.status == Status.REQUESTED


def test_wrong_eye_cannot_be_completed_from_the_question(drill: Drill) -> None:
    drill.register(Eye.OD)
    press(drill.amis, "좌안(OS)으로")
    press(drill.amis, "처방목록 다시 조회")
    dialog = drill.asked
    assert dialog is not None
    assert "요청은 우안(OD)인데 아미스에는 좌안(OS)으로 보입니다" in shown_text(dialog)
    assert not buttons(dialog, "처방 완료")
    press(dialog, "확인")
    assert drill.status == Status.REQUESTED


def test_doubts_are_shown(drill: Drill) -> None:
    drill.register()
    drill.amis.keep_original.setChecked(True)
    drill.amis.yesterday.setChecked(True)
    press(drill.amis, "우안(OD)으로")
    press(drill.amis, "처방목록 다시 조회")
    assert drill.asked is not None
    text = shown_text(drill.asked)
    assert "다른 날짜의 처방입니다" in text and "기존 처방이 아직 남아 있습니다" in text


def test_automatic_change_only_when_everything_is_sure(drill: Drill) -> None:
    drill.practice.engine.tickets.change_settings(DESK, SharedSettings(auto_apply_signals=True))
    drill.register()
    drill.amis.blurry.setChecked(True)
    press(drill.amis, "우안(OD)으로")
    press(drill.amis, "처방목록 다시 조회")
    assert drill.asked is not None and drill.status == Status.REQUESTED
    press(drill.asked, "아직 아님")
    drill.amis.blurry.setChecked(False)
    press(drill.amis, "처방목록 다시 조회")
    assert drill.asked is None and drill.status == Status.RX_CHANGED
    drill.examiner.show_board()
    settle()
    press(drill.examiner.board, "되돌리기")
    assert drill.status == Status.REQUESTED


def test_question_waits_for_the_open_window(drill: Drill) -> None:
    drill.register()
    drill.examiner.actions.phrases()
    press(drill.amis, "우안(OD)으로")
    press(drill.amis, "처방목록 다시 조회")
    writing = drill.examiner.actions.dialog
    assert isinstance(writing, PhraseDialog)
    press(writing, "닫기")
    settle()
    assert drill.asked is not None


def test_question_is_dropped_when_someone_already_did_it(drill: Drill) -> None:
    drill.register()
    drill.examiner.actions.phrases()
    press(drill.amis, "우안(OD)으로")
    press(drill.amis, "처방목록 다시 조회")
    (ticket,) = drill.practice.engine.repository.list_open()
    drill.practice.engine.tickets.move(DESK, ticket.id, ticket.version, Trigger.CONFIRM_RX)
    writing = drill.examiner.actions.dialog
    assert writing is not None
    press(writing, "닫기")
    settle()
    assert drill.asked is None


def test_lost_amis_is_told_and_buttons_still_work(drill: Drill) -> None:
    drill.register()
    drill.amis.lost.setChecked(True)
    drill.room.second(seconds=1)
    drill.examiner.show_board()
    settle()
    assert "아미스를 읽지 못하고 있습니다" in shown_text(drill.examiner.board)
    press(drill.examiner.board, "처방 완료")
    confirm = drill.examiner.actions.dialog
    assert confirm is not None
    press(confirm, "처방 완료")
    assert drill.status == Status.RX_CHANGED
    drill.amis.lost.setChecked(False)
    drill.room.second(seconds=1)
    assert "아미스를 읽지 못하고 있습니다" not in shown_text(drill.examiner.board)
    assert "아미스를 다시 읽고 있습니다." in shown_text(drill.examiner.board)


def test_practice_never_touches_real_data(drill: Drill, tmp_path: Path) -> None:
    drill.register()
    press(drill.amis, "검사실 접수대")
    reception = drill.room.app.desks[-1]
    assert "새 요청:" in shown_text(reception.board) and "연습" in shown_text(reception.board)
    press(drill.amis, "검사실 접수대")
    assert len(drill.room.app.desks) == 3  # 역할마다 하나만
    press(drill.amis, "시간 5분 보내기")
    assert "5분 지연:" in shown_text(reception.board)

    assert drill.room.hospital.engine.repository.list_open() == []
    assert "연습" not in shown_text(drill.main.board)
    reception.board.close()
    settle()
    assert len(drill.room.app.desks) == 2
    drill.amis.close()
    settle()
    assert drill.room.app.desks == [drill.main] and drill.room.app.practice is None
    assert not (tmp_path / "practice").exists()
    assert LocalSettings.load(drill.room.app.local_path).role is None

    drill.room.app.open_practice()  # 다시 켜면 처음부터
    assert drill.room.app.practice is not None
    assert drill.room.app.practice.engine.repository.list_open() == []


def test_practice_can_be_ended_with_a_window_open(drill: Drill) -> None:
    drill.register()
    drill.examiner.actions.register()
    (end,) = [a for a in drill.examiner.menu.actions() if a.text() == "연습 끝내기"]
    end.trigger()
    settle()
    assert drill.room.app.desks == [drill.main]
    drill.room.second(seconds=1)


class BrokenAdapter(ManualAdapter):
    def __init__(self, where: str) -> None:
        self.where = where

    def start(self, on_signal: SignalHandler) -> None:
        if self.where == "start":
            raise RuntimeError

    def health(self) -> AdapterHealth:
        if self.where == "health":
            raise RuntimeError
        return AdapterHealth(ok=True)

    def read_patient(self) -> PatientHint | None:
        raise RuntimeError

    def stop(self) -> None:
        raise RuntimeError


@pytest.mark.parametrize("where", ["start", "health", "read"])
def test_broken_adapter_does_not_stop_the_program(room: Room, where: str) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    desk.show_board()
    desk.link.use(BrokenAdapter(where))
    room.second(seconds=1)
    assert ("연결 부품에 문제가" in shown_text(desk.board)) == (where != "read")
    desk.actions.register()
    assert not registration(desk).suggestion.isVisible()


def test_signal_from_another_thread_reaches_the_screen(room: Room) -> None:
    """화면을 읽는 부품은 따로 도는 흐름에서 신호를 보낸다."""
    desk = room.sit(Role.EXAMINER, "김검사")
    room.hospital.request(no=NO)
    signal = AmisSignal(Trigger.CONFIRM_RX, "screen", 0.99, NO, "SPECTRALIS OCT", Eye.OD)
    worker = Thread(target=lambda: desk.link.arrived.emit(signal))
    worker.start()
    worker.join()
    assert desk.actions.dialog is None
    settle()
    assert isinstance(desk.actions.dialog, SignalDialog)


def test_two_possible_requests_must_be_chosen(room: Room) -> None:
    desk = room.sit(Role.EXAMINER, "김검사")
    first = room.hospital.request(no=NO)
    room.hospital.tickets.create(KIM, NO, "", RxChange("시야검사", ChangeKind.EYE, "사유", Eye.OU, Eye.OD))
    desk.link.arrived.emit(AmisSignal(Trigger.CONFIRM_RX, "screen", 0.99, NO))
    dialog = desk.actions.dialog
    assert isinstance(dialog, SignalDialog)
    press(dialog, "처방 완료")
    assert dialog.problem.text() == "어느 요청인지 골라 주세요."
    chosen = [b for b in dialog._group.buttons() if "SPECTRALIS OCT" in b.text()][0]
    QTest.mouseClick(chosen, Qt.MouseButton.LeftButton)
    press(dialog, "처방 완료")
    now = room.hospital.engine.repository.get(first.id)
    assert now is not None and now.status == Status.RX_CHANGED


def test_nurse_pc_ignores_signals_it_cannot_act_on(room: Room) -> None:
    desk = room.sit(Role.NURSE, "최간호")
    room.hospital.request(no=NO)
    desk.link.arrived.emit(AmisSignal(Trigger.COMPLETE, "screen", 0.99, NO))
    assert desk.actions.dialog is None


# --- PC 점검과 문제 알림 -----------------------------------------------------


def test_checkup_shows_and_copies(room: Room) -> None:
    desk = room.sit(Role.RECEPTION, "박접수")
    room.second(seconds=1)  # 첫 백업
    room.app.log_dir.mkdir()
    (room.app.log_dir / "trouble.log").write_text("지난 문제\n", encoding="utf-8")
    desk.open_checkup()
    settle()
    dialog = desk.actions.dialog
    assert isinstance(dialog, CheckupDialog)
    text = shown_text(dialog)
    assert "저장 폴더" in text and "마지막 " in text and "단축키" in text
    assert "지난 문제" in dialog.log.toPlainText()
    press(dialog, "점검 결과 복사")
    copied = QApplication.clipboard().text()
    assert copied.startswith("처방변경 추적 ") and "[됨] 백업" in copied and "지난 문제" in copied


def test_checkup_finds_what_is_wrong(room: Room, tmp_path: Path) -> None:
    blocked = tmp_path / "막힌 곳"
    blocked.write_text("", encoding="utf-8")
    found = {f.name: f for f in examine(blocked, keys=FakeKeys(taken=0x4E))}
    assert not found["저장 폴더"].ok and "쓸 수 없습니다" in found["저장 폴더"].detail
    assert not found["백업"].ok
    assert found["단축키"].ok and "Ctrl + Alt + N" not in found["단축키"].detail
    held = {f.name: f for f in examine(tmp_path, "ctrl+alt+n", FakeKeys(taken=0x4E))}
    assert "Ctrl + Alt + N (지금 쓰는 중)" in held["단축키"].detail


def test_unexpected_error_in_a_button_is_told(room: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.excepthook", trouble_log._surprise)
    desk = room.sit(Role.RECEPTION, "박접수")
    room.hospital.request()
    room.second(seconds=1)

    def broken(*_: object) -> None:
        raise RuntimeError

    monkeypatch.setattr(room.hospital.tickets, "move", broken)
    press(desk.board, "간호사 전달함")
    assert "예상하지 못한 문제가 생겼습니다" in shown_text(desk.board)
    monkeypatch.undo()
    press(desk.board, "간호사 전달함")  # 프로그램은 계속 쓸 수 있다
    assert only_ticket(room).status == Status.NURSE_NOTIFIED


def test_unpacked_leftovers_are_cleared_but_nothing_else(tmp_path: Path) -> None:
    for name in ("_MEI1", "_MEI2", "rx-old_MEI3"):
        (tmp_path / name / "rx_tracker" / "ui" / "fonts").mkdir(parents=True)
    (tmp_path / "_MEI9").mkdir()  # 다른 프로그램의 것
    clear_leftovers(None)
    assert len(list(tmp_path.iterdir())) == 4
    clear_leftovers(str(tmp_path / "_MEI1"))
    assert sorted(f.name for f in tmp_path.iterdir()) == ["_MEI1", "_MEI9"]


# --- 현장 점검표의 연습 (docs/field-checklist.html 4장의 번호와 같다) --------


@pytest.fixture
def three(drill: Drill) -> tuple[Drill, Desk, Desk]:
    press(drill.amis, "검사실 접수대")
    reception = drill.room.app.desks[-1]
    press(drill.amis, "대표 간호사")
    return drill, reception, drill.room.app.desks[-1]


def test_field_1_whole_way(three: tuple[Drill, Desk, Desk]) -> None:
    drill, reception, nurse = three
    drill.register()
    drill.room.second(seconds=1)
    assert "새 요청: 가*습 | SPECTRALIS OCT | 우안(OD)" in shown_text(reception.board)
    press(reception.board, "간호사 전달함")
    drill.room.second(seconds=1)
    assert "변경 대기: 가*습" in shown_text(nurse.board)
    press(drill.amis, "우안(OD)으로")
    press(drill.amis, "처방목록 다시 조회")
    assert drill.asked is not None
    press(drill.asked, "처방 완료")
    drill.room.second(seconds=1)
    assert drill.status == Status.RX_CHANGED
    press(drill.examiner.mini, "펼치기")
    board = drill.examiner.board
    assert not buttons(board, "전송 완료")[0].isEnabled()
    for text in ("결과 전송", "환자 안내"):
        box = next(b for b in board.findChildren(QCheckBox) if b.isVisible() and b.text() == text)
        QTest.mouseClick(box, Qt.MouseButton.LeftButton, pos=QPoint(9, box.height() // 2))
        settle()
    press(board, "전송 완료")
    assert drill.examiner.actions.dialog is not None
    press(drill.examiner.actions.dialog, "전송 완료")
    assert drill.practice.engine.repository.list_open() == []


def test_field_2_five_minutes_late(three: tuple[Drill, Desk, Desk]) -> None:
    drill, reception, _ = three
    drill.register()
    press(drill.amis, "시간 5분 보내기")
    assert "5분 지연: 가*습" in shown_text(reception.board)


def test_field_4_same_request_twice(three: tuple[Drill, Desk, Desk]) -> None:
    drill, _, _ = three
    drill.register()
    drill.register()
    assert len(drill.practice.engine.repository.list_open()) == 1
    assert "이미 진행 중" in shown_text(drill.examiner.board) + shown_text(drill.examiner.mini)


def test_field_5_refused_then_asked_again(three: tuple[Drill, Desk, Desk]) -> None:
    drill, reception, _ = three
    drill.register()
    drill.room.second(seconds=1)
    press(reception.board, "변경불가")
    dialog = reception.actions.dialog
    assert isinstance(dialog, ReasonDialog)
    press(dialog, "변경불가")
    assert drill.status == Status.REQUESTED  # 사유가 없으면 넘어가지 않는다
    dialog.edit.insert("담당의 확인 필요")
    press(dialog, "변경불가")
    drill.room.second(seconds=1)
    drill.examiner.mini._forget_notice()  # '등록했습니다.'가 사라진 뒤
    settle()
    assert "변경 불가: 가*습 (사유 확인)" in shown_text(drill.examiner.mini)
    drill.examiner.show_board()
    assert "불가 사유: 담당의 확인 필요" in shown_text(drill.examiner.board)
    press(drill.examiner.board, "재요청")
    assert drill.examiner.actions.dialog is not None
    press(drill.examiner.actions.dialog, "재요청")
    assert drill.status == Status.REQUESTED


def test_field_6_undo(three: tuple[Drill, Desk, Desk]) -> None:
    drill, reception, _ = three
    drill.register()
    drill.room.second(seconds=1)
    press(reception.board, "간호사 전달함")
    pressed = drill.status
    assert pressed == Status.NURSE_NOTIFIED
    press(reception.board.snack, "되돌리기")
    assert drill.status == Status.REQUESTED
