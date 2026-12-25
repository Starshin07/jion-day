"""화면 문장, 알림음, 이 PC 의 설정. 창을 띄우지 않고 확인할 수 있는 것들."""

import wave
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from .conftest import DESK, KIM, NURSE, OCT_RIGHT, Hospital

from rx_tracker.core.fsm import Trigger
from rx_tracker.core.model import AlertKind, ChangeKind, Eye, RxChange
from rx_tracker.core.roles import Role, Station
from rx_tracker.ui import texts
from rx_tracker.ui.local_settings import LocalSettings
from rx_tracker.ui.sounds import SoundPlayer, Tone


@pytest.mark.parametrize(
    ("name", "masked"),
    [("홍길동", "홍*동"), ("김가", "김*"), ("남궁민수", "남**수"), ("", ""), ("박", "*")],
)
def test_names_are_masked(name: str, masked: str) -> None:
    assert texts.mask_name(name) == masked


@pytest.mark.parametrize(
    ("before", "after", "sentence"),
    [
        (Eye.OU, Eye.OD, "우안(OD)만 촬영 / 좌안 취소"),
        (Eye.OU, Eye.OS, "좌안(OS)만 촬영 / 우안 취소"),
        (Eye.OD, Eye.OS, "좌안(OS)으로 변경 / 우안 취소"),
        (Eye.OS, Eye.OD, "우안(OD)으로 변경 / 좌안 취소"),
        (Eye.OD, Eye.OU, "양안(OU) 촬영 / 좌안 추가"),
        (Eye.OS, Eye.OU, "양안(OU) 촬영 / 우안 추가"),
    ],
)
def test_eye_sentence_names_both_eyes_correctly(before: Eye, after: Eye, sentence: str) -> None:
    assert texts.eye_sentence(before, after) == sentence


def test_reason_buttons_add_and_remove() -> None:
    once = texts.toggle_part("", "매체 혼탁")
    twice = texts.toggle_part(once, "주시 불량")
    assert (once, twice) == ("매체 혼탁", "매체 혼탁, 주시 불량")
    assert texts.toggle_part(twice, "매체 혼탁") == "주시 불량"


@pytest.mark.parametrize(
    ("text", "left"),
    [
        ("처방변경 우안 촬영 불가", "처방변경 우안"),  # 여러 낱말로 된 카드는 통째로
        ("처방변경 우안", "처방변경"),
        ("우안 직접 적은 말", "우안 직접 적은"),
        ("시우안", ""),  # 카드로 끝나는 듯 보여도 다른 낱말
        ("우안 ", ""),
        ("", ""),
    ],
)
def test_drop_last_card(text: str, left: str) -> None:
    assert texts.drop_last(text, ["우안", "촬영 불가", "불가", "처방변경"]) == left


def test_elapsed() -> None:
    assert texts.elapsed(timedelta(seconds=135)) == "02:15"
    assert texts.elapsed(timedelta(hours=1, minutes=2, seconds=3)) == "1:02:03"
    assert texts.elapsed(timedelta(seconds=-5)) == "00:00"


def sentences(hospital: Hospital, station: Station) -> list[str]:
    snapshot = hospital.tickets.snapshot(station)
    assert snapshot is not None
    return [texts.alert_sentence(view) for view in snapshot.alerts]


def test_alert_sentences_follow_the_plan(hospital: Hospital) -> None:
    tickets = hospital.tickets
    ticket = tickets.create(KIM, "00000001", "홍길동", OCT_RIGHT)
    assert sentences(hospital, DESK) == ["새 요청: 홍*동 | SPECTRALIS OCT | 우안(OD)"]

    ticket = tickets.move(DESK, ticket.id, ticket.version, Trigger.NOTIFY_NURSE)
    assert sentences(hospital, NURSE) == ["변경 대기: 홍*동 | SPECTRALIS OCT | 우안(OD)"]

    hospital.wait(KIM, DESK, NURSE, minutes=5)
    assert sentences(hospital, KIM) == ["5분 지연: 홍*동 | 간호사전달"]
    hospital.wait(KIM, DESK, NURSE, minutes=5)
    assert sentences(hospital, KIM) == ["10분 지연: 홍*동 | 간호사전달"]

    done = tickets.move(DESK, ticket.id, ticket.version, Trigger.CONFIRM_RX)
    assert sentences(hospital, KIM) == ["처방 완료: 홍*동 | SPECTRALIS OCT | 우안(OD)"]
    ticket = tickets.undo(DESK, done.id, done.version)
    tickets.move(DESK, ticket.id, ticket.version, Trigger.REJECT, "교수님 확인 필요")
    assert "변경 불가: 홍*동 (사유 확인)" in sentences(hospital, KIM)


def test_every_alert_kind_has_a_sentence(hospital: Hospital) -> None:
    hospital.tickets.create(KIM, "00000001", "홍길동", OCT_RIGHT)
    snapshot = hospital.tickets.snapshot(DESK)
    assert snapshot is not None
    view = snapshot.alerts[0]
    for kind in AlertKind:
        sentence = texts.alert_sentence(replace(view, alert=replace(view.alert, kind=kind)))
        assert "홍*동" in sentence
        assert "홍길동" not in sentence


def test_unnamed_patient_is_called_by_last_four_digits(hospital: Hospital) -> None:
    change = RxChange("시야검사", ChangeKind.REMOVE, "환자 피로")
    ticket = hospital.tickets.create(KIM, "12345678", "", change)
    assert texts.patient(ticket) == "번호 …5678"


def test_most_urgent_sound_wins(tmp_path: Path) -> None:
    player = SoundPlayer(tmp_path / "sounds")
    assert player.play([AlertKind.NEW_REQUEST]) == Tone.LIGHT
    assert player.play([AlertKind.REJECTED]) == Tone.LOW
    assert player.play([AlertKind.NEW_REQUEST, AlertKind.RX_CHANGED]) == Tone.CLEAR
    assert player.play([AlertKind.RX_CHANGED, AlertKind.OVERDUE]) == Tone.CAUTION
    made = sorted((tmp_path / "sounds").glob("*.wav"))
    assert len(made) == 4
    for path in made:
        with wave.open(str(path)) as file:
            assert 0.2 < file.getnframes() / file.getframerate() < 1.0


def test_local_settings_survive_restart(tmp_path: Path) -> None:
    path = tmp_path / "this-pc.json"
    first = LocalSettings.load(path)
    assert first.role is None
    kept = replace(first, role=Role.EXAMINER, user="김검사", mini_x=-300, theme="light")
    kept.save(path)
    assert LocalSettings.load(path) == kept


@pytest.mark.parametrize("broken", ["", "[]", '{"role": "없는역할"}', '{"station_id": '])
def test_broken_local_settings_ask_again(tmp_path: Path, broken: str) -> None:
    path = tmp_path / "this-pc.json"
    path.write_text(broken, encoding="utf-8")
    assert LocalSettings.load(path).role is None
