"""아미스 연결 부품: 처방목록 비교, 복사한 번호, 가짜 아미스."""

from datetime import date

import pytest

from rx_tracker.adapters import CHOICES, DEFAULT, build
from rx_tracker.adapters.clipboard import ClipboardAdapter
from rx_tracker.adapters.manual import ManualAdapter
from rx_tracker.adapters.mock import MockAdapter, MockAmis
from rx_tracker.adapters.prescriptions import Change, PrescriptionRow, find_change
from rx_tracker.adapters.screen import ScreenAdapter
from rx_tracker.core.model import Eye
from rx_tracker.core.ports import AmisAdapter, AmisSignal, PatientHint

TODAY, OLD = date(2026, 1, 2), date(2025, 7, 1)


def row(
    eye: Eye | None = Eye.OU,
    exam: str = "SPECTRALIS OCT",
    on: date | None = TODAY,
    canceled: bool = False,
) -> PrescriptionRow:
    return PrescriptionRow(exam, eye, on, canceled)


@pytest.mark.parametrize(
    ("what", "before", "now", "expected"),
    [
        ("그대로", [row()], [row()], None),
        ("취소하고 새로", [row()], [row(canceled=True), row(Eye.OD)], Change(row(Eye.OD), True)),
        ("같은 줄의 눈만 고침", [row()], [row(Eye.OD)], Change(row(Eye.OD), True)),
        ("기존이 사라지고 새로", [row()], [row(Eye.OS)], Change(row(Eye.OS), True)),
        ("기존이 남아 있음", [row()], [row(), row(Eye.OD)], Change(row(Eye.OD), False)),
        ("취소만 되고 아직 새것이 없음", [row()], [row(canceled=True)], None),
        ("처음부터 없던 검사", [row(exam="시야검사")], [row(exam="시야검사"), row()], Change(row(), None)),
        ("같은 눈으로 다시 처방", [row()], [row(canceled=True), row()], Change(row(), True)),
        (
            "똑같은 것이 하나 더 생김",
            [row()],
            [row(), row()],
            Change(row(), False),
        ),
        (
            "다른 검사는 그대로 두고 바뀜",
            [row(exam="시야검사"), row()],
            [row(exam="시야검사"), row(canceled=True), row(Eye.OD)],
            Change(row(Eye.OD), True),
        ),
        (
            "예전에 취소된 줄은 상관없음",
            [row(on=OLD, canceled=True), row()],
            [row(on=OLD, canceled=True), row()],
            None,
        ),
        ("눈을 못 읽은 것은 바뀐 것이 아님", [row()], [row(None)], None),
        ("날짜를 못 읽은 것도", [row()], [row(on=None)], None),
        ("순서만 바뀜", [row(), row(Eye.OD)], [row(Eye.OD), row()], None),
        ("띄어쓰기만 다름", [row()], [row(exam="spectralis  OCT")], None),
        ("새 처방의 눈을 못 읽음", [row()], [row(canceled=True), row(None)], Change(row(None), True)),
    ],
)
def test_find_change(
    what: str, before: list[PrescriptionRow], now: list[PrescriptionRow], expected: Change | None
) -> None:
    assert find_change(before, now) == expected, what


@pytest.mark.parametrize(
    ("copied", "number"),
    [
        ("12345678", "12345678"),
        (" 1234 5678\r\n", "12345678"),
        ("1234567", None),
        ("123456789", None),
        ("１２３４５６７８", None),
        ("홍길동 12345678", None),
        ("2026-01-02", None),
        ("", None),
    ],
)
def test_clipboard_reads_only_a_patient_number(copied: str, number: str | None) -> None:
    hint = ClipboardAdapter(lambda: copied, 8).read_patient()
    assert (hint.patient_no if hint else None) == number


def test_chosen_adapter_is_built() -> None:
    def make(key: str) -> AmisAdapter:
        return build(key, lambda: "12345678", 8)

    for choice in CHOICES:
        if choice.ready:
            assert make(choice.key).key == choice.key
    assert make("manual").read_patient() is None
    # 아직 없는 방식이나 모르는 이름이면 기본으로
    assert make(ScreenAdapter.key).key == make("모르는 이름").key == DEFAULT
    assert not ScreenAdapter().health().ok


class Watcher:
    def __init__(self) -> None:
        self.amis = MockAmis(lambda: TODAY)
        self.adapter = MockAdapter(self.amis)
        self.signals: list[AmisSignal] = []
        self.adapter.start(self.signals.append)


def test_mock_reports_a_change() -> None:
    w = Watcher()
    assert w.adapter.read_patient() == PatientHint("99000001", "가연습", "SPECTRALIS OCT")
    w.amis.look()
    assert w.signals == []
    w.amis.prescribe(Eye.OD)
    w.amis.look()
    (signal,) = w.signals
    assert (signal.patient_no, signal.eye_after, signal.prescribed_on, signal.original_canceled) == (
        "99000001",
        Eye.OD,
        TODAY,
        True,
    )


def test_mock_keeps_patients_apart() -> None:
    w = Watcher()
    w.adapter.read_patient()
    w.amis.prescribe(Eye.OD)
    w.amis.selected = w.amis.patients[1]
    w.amis.look()
    assert w.signals == []


def test_mock_that_cannot_read_never_claims_an_eye() -> None:
    w = Watcher()
    w.adapter.read_patient()
    w.amis.prescribe(Eye.OD)
    w.amis.blurry = True
    w.amis.look()
    (signal,) = w.signals
    assert signal.eye_after is None and signal.confidence < 0.9


def test_lost_or_stopped_mock_is_silent() -> None:
    w = Watcher()
    w.adapter.read_patient()
    w.amis.prescribe(Eye.OD)
    w.amis.connected = False
    w.amis.look()
    assert not w.adapter.health().ok and w.adapter.read_patient() is None
    w.amis.connected = True
    w.adapter.stop()
    w.amis.look()
    assert w.signals == []


def test_manual_does_nothing() -> None:
    adapter = ManualAdapter()
    assert adapter.health().ok and not adapter.capabilities
