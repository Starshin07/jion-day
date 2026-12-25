"""모든 PC 가 함께 쓰는 설정."""

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta

import pytest

from rx_tracker.core.errors import InvalidInput, NotAllowed
from rx_tracker.core.messages import DEFAULT_TEMPLATE
from rx_tracker.core.model import AlertKind
from rx_tracker.core.settings import Settings, SharedSettings

from .conftest import DESK, KIM, NURSE, Hospital

CHANGED = SharedSettings(10, 3, 14, "{등록번호} {검사} {변경} 부탁드립니다", True)


def test_defaults_agree() -> None:
    assert Settings().shared == SharedSettings()
    assert Settings().with_shared(CHANGED).shared == CHANGED


def test_change_is_used_at_once_and_after_restart(open_hospital: Callable[..., Hospital]) -> None:
    hospital = open_hospital()
    hospital.tickets.change_settings(DESK, CHANGED)
    ticket = hospital.request()
    text, _ = hospital.tickets.request_message(KIM, ticket.id)
    assert text == "00000001 SPECTRALIS OCT 양안(OU) → 우안(OD) 부탁드립니다"
    hospital.wait(KIM, minutes=9)
    assert AlertKind.OVERDUE not in hospital.ringing(DESK)
    hospital.wait(KIM, minutes=1)
    assert AlertKind.OVERDUE in hospital.ringing(DESK)

    again = open_hospital()
    assert again.tickets.settings.shared == CHANGED
    assert again.tickets.settings.keep_backups_for == timedelta(days=14)


def test_only_reception_changes_them(hospital: Hospital) -> None:
    for station in (KIM, NURSE):
        with pytest.raises(NotAllowed):
            hospital.tickets.change_settings(station, CHANGED)
    assert hospital.tickets.settings.shared == SharedSettings()


@pytest.mark.parametrize(
    "wrong",
    [
        replace(CHANGED, overdue_minutes=0),
        replace(CHANGED, repeat_minutes=61),
        replace(CHANGED, keep_days=15),
        replace(CHANGED, message_template=""),
        replace(CHANGED, message_template="{등록번호} {검사}"),
        replace(CHANGED, message_template=DEFAULT_TEMPLATE + " {주민번호}"),
    ],
)
def test_wrong_values_are_refused(hospital: Hospital, wrong: SharedSettings) -> None:
    with pytest.raises(InvalidInput):
        hospital.tickets.change_settings(DESK, wrong)
    assert hospital.tickets.settings.shared == SharedSettings()


@pytest.mark.parametrize(
    "stored", ["", "[]", "null", '{"overdue_minutes": "5"}', '{"keep_days": true}', '{"keep_days": 999}']
)
def test_broken_settings_do_not_stop_the_program(
    open_hospital: Callable[..., Hospital], stored: str
) -> None:
    repository = open_hospital().engine.repository
    with repository.transaction():
        repository.save_shared_settings(stored)
    assert open_hospital().tickets.settings.shared == SharedSettings()


def test_settings_from_an_older_or_newer_version_still_load() -> None:
    assert SharedSettings.from_json('{"keep_days": 3, "모르는 값": 1}') == SharedSettings(keep_days=3)
