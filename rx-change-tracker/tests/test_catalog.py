"""검사·사유·직원 목록을 현장에서 고치기."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from rx_tracker.core.errors import CatalogConflict, InvalidInput, NotAllowed
from rx_tracker.core.model import CatalogKind

from .conftest import DESK, KIM, NURSE, OCT_RIGHT, Hospital


def names(hospital: Hospital, kind: CatalogKind = CatalogKind.EXAM, parent: int | None = None,
          hidden: bool = False) -> list[str]:
    return [i.name for i in hospital.catalog.items(kind, parent, hidden)]


def test_starts_with_two_exams(hospital: Hospital) -> None:
    assert names(hospital) == ["SPECTRALIS OCT", "시야검사"]
    oct_id = hospital.catalog.items(CatalogKind.EXAM)[0].id
    assert "매체 혼탁" in names(hospital, CatalogKind.REASON, oct_id)


def test_add_rename_reorder_hide(hospital: Hospital) -> None:
    fundus = hospital.catalog.add(DESK, CatalogKind.EXAM, " 안저촬영 ")
    hospital.catalog.rename(DESK, fundus.id, "안저 촬영")
    ids = [i.id for i in hospital.catalog.items(CatalogKind.EXAM)]
    hospital.catalog.reorder(DESK, [ids[2], ids[0], ids[1]])
    assert names(hospital) == ["안저 촬영", "SPECTRALIS OCT", "시야검사"]
    hospital.catalog.set_hidden(DESK, ids[0], True)
    assert names(hospital) == ["안저 촬영", "시야검사"]
    assert names(hospital, hidden=True) == ["안저 촬영", "SPECTRALIS OCT", "시야검사"]
    hospital.catalog.set_hidden(DESK, ids[0], False)
    assert names(hospital) == ["안저 촬영", "SPECTRALIS OCT", "시야검사"]


def test_reasons_belong_to_one_exam(hospital: Hospital) -> None:
    first, second = hospital.catalog.items(CatalogKind.EXAM)
    hospital.catalog.add(DESK, CatalogKind.REASON, "산동 안 됨", first.id)
    hospital.catalog.add(DESK, CatalogKind.REASON, "산동 안 됨", second.id)
    with pytest.raises(CatalogConflict):
        hospital.catalog.add(DESK, CatalogKind.REASON, "산동  안됨", first.id)
    with pytest.raises(InvalidInput):
        hospital.catalog.add(DESK, CatalogKind.REASON, "산동 안 됨")


def test_same_name_is_refused_even_if_hidden(hospital: Hospital) -> None:
    exam = hospital.catalog.items(CatalogKind.EXAM)[1]
    hospital.catalog.set_hidden(DESK, exam.id, True)
    with pytest.raises(CatalogConflict, match="숨긴 목록"):
        hospital.catalog.add(DESK, CatalogKind.EXAM, "시야 검사")


def test_reorder_refuses_outdated_list(hospital: Hospital) -> None:
    ids = [i.id for i in hospital.catalog.items(CatalogKind.EXAM)]
    hospital.catalog.add(DESK, CatalogKind.EXAM, "각막지형도")
    with pytest.raises(CatalogConflict, match="다른 PC"):
        hospital.catalog.reorder(DESK, ids[::-1])


def test_only_desk_can_change_lists(hospital: Hospital) -> None:
    with pytest.raises(NotAllowed):
        hospital.catalog.add(KIM, CatalogKind.STAFF, "신검사")
    exam = hospital.catalog.items(CatalogKind.EXAM)[0]
    with pytest.raises(NotAllowed):
        hospital.catalog.rename(KIM, exam.id, "다른 이름")
    with pytest.raises(NotAllowed):
        hospital.catalog.set_hidden(KIM, exam.id, True)
    with pytest.raises(NotAllowed):
        hospital.catalog.reorder(KIM, [i.id for i in hospital.catalog.items(CatalogKind.EXAM)])
    hospital.catalog.add(DESK, CatalogKind.STAFF, "신검사")
    assert names(hospital, CatalogKind.STAFF) == ["신검사"]


def test_change_reaches_other_pcs(hospital: Hospital) -> None:
    before = hospital.tickets.snapshot(KIM)
    assert before is not None
    hospital.catalog.add(DESK, CatalogKind.EXAM, "각막지형도")
    assert hospital.tickets.snapshot(KIM, before.revision) is not None


def test_exam_not_in_list_can_be_typed_and_old_records_keep_their_name(hospital: Hospital) -> None:
    typed = hospital.tickets.create(KIM, "00000001", "", replace(OCT_RIGHT, exam_name="ERG"))
    assert typed.change.exam_name == "ERG"
    listed = hospital.tickets.create(KIM, "00000002", "", replace(OCT_RIGHT, exam_name="시야 검사"))
    assert listed.change.exam_name == "시야검사"
    hospital.catalog.rename(DESK, hospital.catalog.items(CatalogKind.EXAM)[1].id, "험프리 시야")
    kept = hospital.engine.repository.get(listed.id)
    assert kept is not None and kept.change.exam_name == "시야검사"


def test_anyone_can_change_phrase_cards(hospital: Hospital) -> None:
    assert names(hospital, CatalogKind.PHRASE)[:4] == ["처방변경", "우안", "좌안", "처방확인"]
    card = hospital.catalog.add(KIM, CatalogKind.PHRASE, "재촬영 필요")
    hospital.catalog.rename(NURSE, card.id, "재촬영")
    first = hospital.catalog.items(CatalogKind.PHRASE)[0]
    hospital.catalog.remove(KIM, first.id)
    assert names(hospital, CatalogKind.PHRASE)[0] == "우안"
    assert names(hospital, CatalogKind.PHRASE)[-1] == "재촬영"


def test_removed_cards_do_not_come_back(open_hospital: Callable[..., Hospital]) -> None:
    hospital = open_hospital()
    for card in hospital.catalog.items(CatalogKind.PHRASE):
        hospital.catalog.remove(KIM, card.id)
    assert names(open_hospital(), CatalogKind.PHRASE) == []
    hospital = open_hospital()
    hospital.catalog.add(KIM, CatalogKind.PHRASE, "우안")  # 지운 이름을 다시 쓸 수 있다
    assert names(hospital, CatalogKind.PHRASE) == ["우안"]


def test_only_cards_can_be_removed(hospital: Hospital) -> None:
    exam = hospital.catalog.items(CatalogKind.EXAM)[0]
    with pytest.raises(InvalidInput, match="지우지 않고 숨깁니다"):
        hospital.catalog.remove(DESK, exam.id)
    card = hospital.catalog.items(CatalogKind.PHRASE)[0]
    with pytest.raises(InvalidInput, match="숨기지 않고 지웁니다"):
        hospital.catalog.set_hidden(KIM, card.id, True)


@pytest.mark.parametrize("text", ["12345678", "12345678 우안", "등록번호12345678"])
def test_cards_cannot_hold_a_patient_number(hospital: Hospital, text: str) -> None:
    """카드는 모든 PC 에 계속 남는다."""
    with pytest.raises(InvalidInput, match="환자 등록번호"):
        hospital.catalog.add(KIM, CatalogKind.PHRASE, text)
    card = hospital.catalog.items(CatalogKind.PHRASE)[0]
    with pytest.raises(InvalidInput, match="환자 등록번호"):
        hospital.catalog.rename(KIM, card.id, text)
