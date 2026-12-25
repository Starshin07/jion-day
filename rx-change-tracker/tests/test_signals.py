"""아미스에서 읽은 내용을 얼마나 믿을지. 실제 화면을 받기 전이라 신호를 흉내 내서 확인한다."""

from collections.abc import Callable
from dataclasses import replace
from datetime import date

import pytest

from rx_tracker.core.events import Concern, SignalNeedsConfirm
from rx_tracker.core.fsm import Status, Trigger
from rx_tracker.core.model import Eye
from rx_tracker.core.ports import AmisSignal
from rx_tracker.core.service import SignalResult

from .conftest import DESK, KIM, Hospital

PERFECT = AmisSignal(
    Trigger.CONFIRM_RX, "ocr", 0.99, "00000001", "SPECTRALIS OCT", Eye.OD, date(2026, 1, 2), True
)


def listen(hospital: Hospital) -> list[SignalNeedsConfirm]:
    asked: list[SignalNeedsConfirm] = []
    hospital.engine.bus.subscribe(SignalNeedsConfirm, asked.append)
    return asked


def test_asks_by_default_and_only_once(hospital: Hospital) -> None:
    asked = listen(hospital)
    t = hospital.request()
    assert hospital.tickets.handle_signal(KIM, PERFECT) == SignalResult.ASKED
    assert hospital.tickets.handle_signal(KIM, PERFECT) == SignalResult.IGNORED
    assert [(a.candidates, a.concerns) for a in asked] == [((t,), ())]
    kept = hospital.engine.repository.get(t.id)
    assert kept is not None and kept.status == Status.REQUESTED


def test_auto_apply_when_everything_is_verified(open_hospital: Callable[..., Hospital]) -> None:
    hospital = open_hospital(auto_apply_signals=True)
    t = hospital.request()
    assert hospital.tickets.handle_signal(KIM, PERFECT) == SignalResult.APPLIED
    kept = hospital.engine.repository.get(t.id)
    assert kept is not None and kept.status == Status.RX_CHANGED
    assert hospital.tickets.history(t.id)[-1].source == "ocr"
    assert hospital.tickets.handle_signal(KIM, PERFECT) == SignalResult.IGNORED


@pytest.mark.parametrize(
    ("signal", "concern"),
    [
        (replace(PERFECT, eye_after=Eye.OS), Concern.WRONG_EYE),
        (replace(PERFECT, prescribed_on=date(2025, 7, 1)), Concern.OTHER_DATE),
        (replace(PERFECT, original_canceled=False), Concern.ORIGINAL_REMAINS),
        (replace(PERFECT, original_canceled=None), Concern.NOT_VERIFIED),
        (replace(PERFECT, eye_after=None), Concern.NOT_VERIFIED),
        (replace(PERFECT, confidence=0.6), Concern.NOT_VERIFIED),
    ],
)
def test_anything_doubtful_is_asked_even_with_auto_apply(
    open_hospital: Callable[..., Hospital], signal: AmisSignal, concern: Concern
) -> None:
    hospital = open_hospital(auto_apply_signals=True)
    asked = listen(hospital)
    t = hospital.request()
    assert hospital.tickets.handle_signal(KIM, signal) == SignalResult.ASKED
    assert asked[0].concerns == (concern,)
    kept = hospital.engine.repository.get(t.id)
    assert kept is not None and kept.status == Status.REQUESTED


def test_patient_without_request_is_ignored(hospital: Hospital) -> None:
    hospital.request()
    other = replace(PERFECT, patient_no="00000002")
    assert hospital.tickets.handle_signal(KIM, other) == SignalResult.IGNORED


def test_unreadable_patient_number_is_never_applied(
    open_hospital: Callable[..., Hospital],
) -> None:
    hospital = open_hospital(auto_apply_signals=True)
    hospital.request()
    unknown = replace(PERFECT, patient_no=None)
    assert hospital.tickets.handle_signal(DESK, unknown) == SignalResult.ASKED
