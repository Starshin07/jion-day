"""등록부터 전송완료까지, 그리고 현장에서 생기는 예외."""

from dataclasses import replace

import pytest

from rx_tracker.core.errors import (
    DuplicateTicket,
    InvalidInput,
    NotAllowed,
    StaleTicket,
    TicketNotFound,
)
from rx_tracker.core.fsm import Status, Trigger
from rx_tracker.core.model import ChangeKind, EntryKind, Eye, PatientState, RxChange
from rx_tracker.core.roles import Station

from .conftest import DESK, KIM, LEE, NURSE, OCT_RIGHT, SOLO, Hospital


def test_whole_journey(hospital: Hospital) -> None:
    t = hospital.request()
    t = hospital.tickets.move(DESK, t.id, t.version, Trigger.NOTIFY_NURSE)
    t = hospital.tickets.move(NURSE, t.id, t.version, Trigger.CONFIRM_RX)
    t = hospital.tickets.set_result_sent(KIM, t.id, t.version, True)
    t = hospital.tickets.set_patient_state(KIM, t.id, t.version, PatientState.GUIDED)
    t = hospital.tickets.move(KIM, t.id, t.version, Trigger.COMPLETE)
    assert t.status == Status.SENT
    assert t.closed_at is not None
    assert hospital.tickets.list_closed(t.created_at) == [t]
    log = [(e.actor, e.kind, e.to_status) for e in hospital.tickets.history(t.id)]
    assert log == [
        ("김검사", EntryKind.CREATED, Status.REQUESTED),
        ("박접수", EntryKind.MOVED, Status.NURSE_NOTIFIED),
        ("최간호", EntryKind.MOVED, Status.RX_CHANGED),
        ("김검사", EntryKind.CHECKED, None),
        ("김검사", EntryKind.CHECKED, None),
        ("김검사", EntryKind.MOVED, Status.SENT),
    ]


def test_examiner_can_finish_alone_when_desk_is_busy(hospital: Hospital) -> None:
    t = hospital.request()
    t = hospital.tickets.move(KIM, t.id, t.version, Trigger.CONFIRM_RX)
    assert t.status == Status.RX_CHANGED


def test_complete_needs_both_checks_and_left_patient_counts(hospital: Hospital) -> None:
    t = hospital.request()
    t = hospital.tickets.move(DESK, t.id, t.version, Trigger.CONFIRM_RX)
    with pytest.raises(InvalidInput, match="결과 전송, 환자 안내"):
        hospital.tickets.move(KIM, t.id, t.version, Trigger.COMPLETE)
    t = hospital.tickets.set_patient_state(DESK, t.id, t.version, PatientState.LEFT)
    with pytest.raises(InvalidInput, match="결과 전송$"):
        hospital.tickets.move(KIM, t.id, t.version, Trigger.COMPLETE)
    t = hospital.tickets.set_result_sent(KIM, t.id, t.version, True)
    assert hospital.tickets.move(KIM, t.id, t.version, Trigger.COMPLETE).status == Status.SENT


def test_result_cannot_be_checked_before_prescription_changed(hospital: Hospital) -> None:
    t = hospital.request()
    with pytest.raises(NotAllowed):
        hospital.tickets.set_result_sent(KIM, t.id, t.version, True)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (replace(OCT_RIGHT, eye_after=None), "눈을 모두"),
        (replace(OCT_RIGHT, eye_after=Eye.OU), "같습니다"),
        (replace(OCT_RIGHT, reason="  "), "사유"),
        (replace(OCT_RIGHT, exam_name=" "), "검사 이름"),
        (RxChange("SPECTRALIS OCT", ChangeKind.OTHER, "사유"), "무엇으로"),
        (RxChange("SPECTRALIS OCT", ChangeKind.REMOVE, "사유", Eye.OU), "눈을 고르지"),
    ],
)
def test_incomplete_request_is_refused(
    hospital: Hospital, change: RxChange, message: str
) -> None:
    with pytest.raises(InvalidInput, match=message):
        hospital.tickets.create(KIM, "00000001", "연습환자", change)
    assert hospital.engine.repository.list_open() == []


def test_patient_number_and_user_are_required(hospital: Hospital) -> None:
    for no in ("  ", "1234567", "123456789", "1234567a"):
        with pytest.raises(InvalidInput, match="숫자 8자리"):
            hospital.request(no=no)
    with pytest.raises(InvalidInput, match="작업자"):
        hospital.request(replace(KIM, user=" "))


def test_double_click_or_other_room_opens_the_existing_one(hospital: Hospital) -> None:
    first = hospital.request()
    for station, no, exam in (
        (KIM, "00000001", "SPECTRALIS OCT"),
        (LEE, " 0000 0001 ", "spectralis  oct"),
    ):
        with pytest.raises(DuplicateTicket, match="담당 김검사") as caught:
            hospital.tickets.create(station, no, "", replace(OCT_RIGHT, exam_name=exam))
        assert caught.value.existing == first


def test_similar_exam_names_are_different(hospital: Hospital) -> None:
    for exam in ("시야검사 24-2", "시야검사 30-2"):
        hospital.tickets.create(KIM, "00000001", "", replace(OCT_RIGHT, exam_name=exam))
    assert len(hospital.engine.repository.list_open()) == 2


def test_late_click_is_told_who_was_first(hospital: Hospital) -> None:
    seen = hospital.request()
    hospital.tickets.move(DESK, seen.id, seen.version, Trigger.NOTIFY_NURSE)
    with pytest.raises(StaleTicket, match="이미 박접수님이 '간호사전달'") as caught:
        hospital.tickets.move(KIM, seen.id, seen.version, Trigger.CANCEL, "잘못 등록")
    assert caught.value.latest.status == Status.NURSE_NOTIFIED


def test_role_limits(hospital: Hospital) -> None:
    t = hospital.request()
    for station, trigger in (
        (KIM, Trigger.NOTIFY_NURSE),
        (KIM, Trigger.REJECT),
        (DESK, Trigger.COMPLETE),
        (NURSE, Trigger.CANCEL),
    ):
        with pytest.raises(NotAllowed, match="누를 수 없습니다"):
            hospital.tickets.move(station, t.id, t.version, trigger, "사유")
    with pytest.raises(NotAllowed):
        hospital.request(DESK, no="00000002")
    with pytest.raises(NotAllowed):
        hospital.tickets.hand_over(NURSE, t.id, t.version, "이검사")


def test_reason_is_required_to_reject_and_cancel(hospital: Hospital) -> None:
    t = hospital.request()
    for trigger in (Trigger.REJECT, Trigger.CANCEL):
        with pytest.raises(InvalidInput, match="사유"):
            hospital.tickets.move(DESK, t.id, t.version, trigger, " ")


def test_wrong_eye_goes_back_and_checks_are_cleared(hospital: Hospital) -> None:
    t = hospital.request()
    _, t = hospital.tickets.request_message(KIM, t.id)
    t = hospital.tickets.move(DESK, t.id, t.version, Trigger.CONFIRM_RX)
    t = hospital.tickets.set_result_sent(KIM, t.id, t.version, True)
    checked = hospital.tickets.set_patient_state(KIM, t.id, t.version, PatientState.GUIDED)
    again = hospital.tickets.move(
        KIM, t.id, checked.version, Trigger.REREQUEST, "좌안으로 잘못 바뀜"
    )
    assert again.status == Status.REQUESTED
    assert (again.result_sent_at, again.message_copied_at) == (None, None)
    assert again.patient_state == PatientState.WAITING
    assert again.status_note == "좌안으로 잘못 바뀜"

    undone = hospital.tickets.undo(KIM, t.id, again.version)
    assert replace(undone, version=0) == replace(checked, version=0)


def test_undo_restores_clock_and_works_only_once(hospital: Hospital) -> None:
    t = hospital.request()
    hospital.clock.forward(minutes=4)
    moved = hospital.tickets.move(DESK, t.id, t.version, Trigger.NOTIFY_NURSE)
    hospital.clock.forward(minutes=2)
    undone = hospital.tickets.undo(DESK, t.id, moved.version)
    assert (undone.status, undone.status_since) == (Status.REQUESTED, t.status_since)
    assert hospital.tickets.is_overdue(undone, hospital.clock.now())
    with pytest.raises(NotAllowed, match="되돌릴 것이 없습니다"):
        hospital.tickets.undo(DESK, t.id, undone.version)


def test_undo_keeps_what_others_did_meanwhile(hospital: Hospital) -> None:
    t = hospital.request()
    t = hospital.tickets.move(DESK, t.id, t.version, Trigger.NOTIFY_NURSE)
    t = hospital.tickets.hand_over(KIM, t.id, t.version, "이검사")
    t = hospital.tickets.set_memo(LEE, t.id, t.version, "3번 방 앞 대기")
    t = hospital.tickets.undo(DESK, t.id, t.version)
    assert (t.owner, t.memo) == ("이검사", "3번 방 앞 대기")


def test_only_the_one_who_pressed_can_undo(hospital: Hospital) -> None:
    t = hospital.request()
    t = hospital.tickets.move(DESK, t.id, t.version, Trigger.NOTIFY_NURSE)
    with pytest.raises(NotAllowed, match="박접수님이 누른 것"):
        hospital.tickets.undo(KIM, t.id, t.version)
    moved_seat = replace(DESK, id="desk-2")
    assert hospital.tickets.undo(moved_seat, t.id, t.version).status == Status.REQUESTED


def test_undo_of_cancel_is_blocked_if_registered_again(hospital: Hospital) -> None:
    t = hospital.request()
    t = hospital.tickets.move(KIM, t.id, t.version, Trigger.CANCEL, "잘못 등록")
    again = hospital.request()
    with pytest.raises(DuplicateTicket) as caught:
        hospital.tickets.undo(KIM, t.id, t.version)
    assert caught.value.existing == again


def test_closed_ticket_is_locked_except_undo(hospital: Hospital) -> None:
    t = hospital.request()
    t = hospital.tickets.move(KIM, t.id, t.version, Trigger.CANCEL, "환자 귀가")
    with pytest.raises(NotAllowed, match="끝난 건"):
        hospital.tickets.set_memo(KIM, t.id, t.version, "메모")
    with pytest.raises(NotAllowed, match="'취소' 단계"):
        hospital.tickets.move(KIM, t.id, t.version, Trigger.CONFIRM_RX)
    assert hospital.tickets.undo(KIM, t.id, t.version).status == Status.REQUESTED


def test_content_is_locked_once_nurse_has_it(hospital: Hospital) -> None:
    t = hospital.request()
    left = replace(OCT_RIGHT, eye_after=Eye.OS, reason="우안 촬영 불가")
    t = hospital.tickets.edit(KIM, t.id, t.version, left)
    assert t.change.eye_after == Eye.OS
    t = hospital.tickets.move(DESK, t.id, t.version, Trigger.NOTIFY_NURSE)
    with pytest.raises(NotAllowed, match="내용을 고칠 수 없습니다"):
        hospital.tickets.edit(KIM, t.id, t.version, OCT_RIGHT)


def test_message_for_amis(hospital: Hospital) -> None:
    t = hospital.request()
    text, t = hospital.tickets.request_message(KIM, t.id)
    time = hospital.clock.now().strftime("%H:%M")
    assert text == (
        "[처방변경 요청] 00000001 연습환자 / SPECTRALIS OCT / 양안(OU) → 우안(OD) / "
        f"사유: 좌안 촬영 불가 / 검사자: 김검사 ({time})"
    )
    t = hospital.tickets.move(KIM, t.id, t.version, Trigger.CONFIRM_RX)
    t = hospital.tickets.move(KIM, t.id, t.version, Trigger.REREQUEST, "좌안으로 바뀜")
    text, _ = hospital.tickets.request_message(KIM, t.id)
    assert text.startswith("[처방변경 재요청]")
    assert "(재요청: 좌안으로 바뀜)" in text


def test_solo_pc_can_do_everything(hospital: Hospital) -> None:
    t = hospital.request(SOLO)
    for trigger in (Trigger.NOTIFY_NURSE, Trigger.REJECT, Trigger.REREQUEST, Trigger.CONFIRM_RX):
        t = hospital.tickets.move(SOLO, t.id, t.version, trigger, "사유")
    assert t.status == Status.RX_CHANGED


def test_unknown_ticket(hospital: Hospital) -> None:
    station: Station = KIM
    with pytest.raises(TicketNotFound):
        hospital.tickets.set_memo(station, "없는 번호", 1, "")
