"""알림은 관련된 PC 에만, 한 번만, 그리고 아무도 못 듣는 일이 없게."""

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta

from rx_tracker.core.events import AlertRaised, EventBus, TicketChanged
from rx_tracker.core.fsm import Status, Trigger
from rx_tracker.core.model import AlertKind

from .conftest import DESK, KIM, LEE, NURSE, OCT_RIGHT, SOLO, Hospital


def test_each_step_rings_only_the_right_pc(hospital: Hospital) -> None:
    def ringing() -> list[list[AlertKind]]:
        return [hospital.ringing(s) for s in (KIM, LEE, DESK, NURSE)]

    t = hospital.request()
    assert ringing() == [[], [], [AlertKind.NEW_REQUEST], []]
    hospital.clock.forward(seconds=10)
    t = hospital.tickets.move(DESK, t.id, t.version, Trigger.NOTIFY_NURSE)
    assert ringing() == [[], [], [], [AlertKind.NURSE_NOTIFIED]]
    hospital.clock.forward(seconds=10)
    t = hospital.tickets.move(NURSE, t.id, t.version, Trigger.CONFIRM_RX)
    assert ringing() == [[AlertKind.RX_CHANGED], [], [], []]
    hospital.clock.forward(seconds=10)
    hospital.tickets.move(KIM, t.id, t.version, Trigger.REREQUEST, "반대쪽 눈")
    assert ringing() == [[], [], [AlertKind.REREQUESTED], []]


def test_overdue_at_exactly_five_minutes(hospital: Hospital) -> None:
    t = hospital.request()
    hospital.tickets.acknowledge(DESK, t.id)
    hospital.wait(KIM, DESK, minutes=4, seconds=59)
    assert hospital.ringing(KIM) == hospital.ringing(DESK) == []
    hospital.wait(KIM, DESK, seconds=1)
    assert hospital.ringing(KIM) == hospital.ringing(DESK) == [AlertKind.OVERDUE]
    assert hospital.ringing(NURSE) == hospital.ringing(LEE) == []
    snapshot = hospital.tickets.snapshot(LEE)
    assert snapshot is not None and snapshot.overdue_ids == {t.id}


def test_overdue_after_prescription_changed_rings_only_the_examiner(hospital: Hospital) -> None:
    t = hospital.request()
    hospital.clock.forward(minutes=1)
    hospital.tickets.move(DESK, t.id, t.version, Trigger.CONFIRM_RX)
    hospital.tickets.acknowledge(KIM, t.id)
    hospital.wait(KIM, DESK, NURSE, minutes=5)
    assert hospital.ringing(KIM) == [AlertKind.OVERDUE]
    assert hospital.ringing(DESK) == hospital.ringing(NURSE) == []


def test_repeats_every_five_minutes_until_acknowledged(hospital: Hospital) -> None:
    raised: list[AlertRaised] = []
    t = hospital.request()
    hospital.engine.bus.subscribe(AlertRaised, raised.append)

    def count() -> int:
        return sum(1 for r in raised if r.alert.audience == "OWNER")

    hospital.wait(KIM, minutes=5)
    for _ in range(10):
        hospital.wait(KIM, seconds=5)
    assert count() == 1
    hospital.wait(KIM, minutes=5)
    assert count() == 2
    hospital.tickets.acknowledge(KIM, t.id)
    hospital.wait(KIM, minutes=30)
    assert count() == 2
    assert hospital.ringing(KIM) == []
    assert hospital.ringing(DESK)  # 접수대는 아직 확인하지 않았으므로 계속 울린다


def test_restart_does_not_repeat_or_forget(open_hospital: Callable[..., Hospital]) -> None:
    before = open_hospital()
    t = before.request()
    before.wait(KIM, minutes=5)
    before.tickets.acknowledge(KIM, t.id)
    after = open_hospital()
    after.wait(KIM, seconds=30)
    assert after.ringing(KIM) == []
    assert AlertKind.OVERDUE in after.ringing(DESK)


def test_time_while_switched_off_counts(open_hospital: Callable[..., Hospital]) -> None:
    open_hospital().request()
    after = open_hospital()
    after.wait(KIM, minutes=20)
    assert after.ringing(KIM) == [AlertKind.OVERDUE]


def test_absent_examiner_falls_back_to_desk(hospital: Hospital) -> None:
    t = hospital.request()
    hospital.wait(KIM, LEE, DESK, minutes=2)
    t = hospital.tickets.move(NURSE, t.id, t.version, Trigger.CONFIRM_RX)
    hospital.wait(KIM, LEE, DESK, seconds=59)
    assert hospital.ringing(DESK) == []
    someone_else_sits = replace(KIM, user="정검사")
    hospital.wait(someone_else_sits, LEE, DESK, minutes=1)
    assert hospital.ringing(DESK) == [AlertKind.OWNER_ABSENT]

    hospital.tickets.acknowledge(DESK, t.id)
    assert hospital.ringing(KIM) == [AlertKind.RX_CHANGED]  # 돌아온 담당자는 여전히 듣는다
    hospital.wait(LEE, DESK, minutes=2)
    assert hospital.ringing(DESK) == []  # 접수대가 확인했으면 같은 일로 다시 울리지 않는다


def test_present_examiner_is_not_treated_as_absent(hospital: Hospital) -> None:
    t = hospital.request()
    hospital.wait(KIM, DESK, minutes=2)
    hospital.tickets.move(NURSE, t.id, t.version, Trigger.CONFIRM_RX)
    for _ in range(4):
        hospital.wait(KIM, DESK, minutes=1)
    assert hospital.ringing(DESK) == []


def test_hand_over_moves_alerts_and_tells_new_owner(hospital: Hospital) -> None:
    t = hospital.request()
    hospital.clock.forward(minutes=1)
    t = hospital.tickets.move(DESK, t.id, t.version, Trigger.CONFIRM_RX)
    hospital.tickets.acknowledge(KIM, t.id)
    hospital.tickets.hand_over(KIM, t.id, t.version, "이검사")
    assert hospital.ringing(KIM) == []
    assert hospital.ringing(LEE) == [AlertKind.HANDED_OVER]


def test_wrong_button_undone_tells_the_one_who_heard_it(hospital: Hospital) -> None:
    t = hospital.request()
    hospital.clock.forward(minutes=1)
    t = hospital.tickets.move(DESK, t.id, t.version, Trigger.CONFIRM_RX)
    assert hospital.ringing(KIM) == [AlertKind.RX_CHANGED]
    hospital.tickets.undo(DESK, t.id, t.version)
    assert hospital.ringing(KIM) == [AlertKind.UNDONE]


def test_cancel_stops_people_already_working_on_it(hospital: Hospital) -> None:
    t = hospital.request()
    hospital.clock.forward(minutes=1)
    t = hospital.tickets.move(DESK, t.id, t.version, Trigger.NOTIFY_NURSE)
    hospital.clock.forward(minutes=1)
    hospital.tickets.move(KIM, t.id, t.version, Trigger.CANCEL, "양안 촬영 성공")
    assert hospital.ringing(NURSE) == hospital.ringing(DESK) == [AlertKind.CANCELED]
    assert hospital.ringing(KIM) == []


def test_edit_tells_desk_again_even_if_acknowledged(hospital: Hospital) -> None:
    t = hospital.request()
    hospital.tickets.acknowledge(DESK, t.id)
    for _ in range(2):
        t = hospital.tickets.edit(KIM, t.id, t.version, replace(OCT_RIGHT, detail="재확인"))
        assert hospital.ringing(DESK) == [AlertKind.EDITED]
        hospital.tickets.acknowledge(DESK, t.id)


def test_solo_pc_rings_once_not_three_times(hospital: Hospital) -> None:
    hospital.request(SOLO)
    hospital.wait(SOLO, minutes=5)
    assert hospital.ringing(SOLO) == [AlertKind.OVERDUE]


def test_snapshot_is_skipped_when_nothing_changed(hospital: Hospital) -> None:
    hospital.request()
    first = hospital.tickets.snapshot(LEE)
    assert first is not None
    hospital.wait(minutes=1)
    assert hospital.tickets.snapshot(LEE, first.revision) is None
    hospital.wait(minutes=4)
    assert hospital.tickets.snapshot(LEE, first.revision) is not None


def test_overdue_first_then_longest_waiting(hospital: Hospital) -> None:
    old = hospital.request(no="00000001")
    hospital.clock.forward(minutes=1)
    waiting = hospital.request(no="00000002")
    hospital.clock.forward(minutes=1)
    newest = hospital.request(no="00000003")
    hospital.clock.forward(minutes=1)
    hospital.tickets.move(DESK, old.id, old.version, Trigger.NOTIFY_NURSE)
    hospital.clock.forward(minutes=3)
    snapshot = hospital.tickets.snapshot(DESK)
    assert snapshot is not None
    assert [t.id for t in snapshot.tickets] == [waiting.id, newest.id, old.id]
    assert snapshot.overdue_ids == {waiting.id}


def test_one_broken_listener_does_not_stop_others() -> None:
    bus = EventBus()
    heard: list[int] = []

    def broken(_: object) -> None:
        raise ValueError

    bus.subscribe(TicketChanged, broken)
    stop = bus.subscribe(TicketChanged, lambda _: heard.append(1))
    bus.publish(TicketChanged(None, None))  # type: ignore[arg-type]
    stop()
    bus.publish(TicketChanged(None, None))  # type: ignore[arg-type]
    assert heard == [1]


def test_time_limit_can_differ_per_status(open_hospital: Callable[..., Hospital]) -> None:
    hospital = open_hospital(overdue_after={Status.REQUESTED: timedelta(minutes=2)})
    hospital.request()
    hospital.wait(KIM, minutes=2)
    assert hospital.ringing(KIM) == [AlertKind.OVERDUE]
