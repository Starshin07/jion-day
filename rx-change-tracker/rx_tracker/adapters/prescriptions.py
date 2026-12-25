"""처방목록 비교. 화면을 어떻게 읽었는지와 상관없이, 앞서 본 목록과 지금 목록만 견준다.

아미스가 '기존 처방 취소 + 새 처방 추가'로 바꾸는지, 같은 줄의 눈만 고치는지 아직 모르므로
둘 다 알아본다.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date

from ..core.model import Eye
from ..core.text import match_key


@dataclass(frozen=True, slots=True)
class PrescriptionRow:
    """처방목록의 한 줄. 읽지 못한 값은 None 으로 둔다."""

    exam_name: str
    eye: Eye | None
    prescribed_on: date | None
    canceled: bool = False


@dataclass(frozen=True, slots=True)
class Change:
    new: PrescriptionRow
    original_canceled: bool | None  # 견줄 기존 처방이 없었으면 None


def find_change(before: Sequence[PrescriptionRow], now: Sequence[PrescriptionRow]) -> Change | None:
    """새로 생기거나 눈이 바뀐 처방 하나. 여럿이면 맨 아래 것."""
    originals = [row for row in before if not row.canceled]
    newly_canceled, _ = _match(
        [row for row in now if row.canceled], [row for row in before if row.canceled]
    )
    _, still_there = _match(
        [replace(row, canceled=False) for row in newly_canceled], originals
    )
    fresh, gone = _match([row for row in now if not row.canceled], still_there)
    if not fresh:
        return None
    new = fresh[-1]

    def same_exam(rows: Sequence[PrescriptionRow]) -> int:
        return sum(match_key(row.exam_name) == match_key(new.exam_name) for row in rows)

    if not same_exam(originals):
        return Change(new, None)
    return Change(new, original_canceled=same_exam(still_there) == same_exam(gone))


def _match(
    rows: Sequence[PrescriptionRow], others: Sequence[PrescriptionRow]
) -> tuple[list[PrescriptionRow], list[PrescriptionRow]]:
    """짝을 지우고 남은 것들. 똑같은 것끼리 먼저, 그다음 못 읽은 칸이 있는 것을 짝짓는다."""
    left, right = list(rows), list(others)
    checks: tuple[Callable[[PrescriptionRow, PrescriptionRow], bool], ...] = (_equal, _alike)
    for check in checks:
        for row in list(left):
            pair = next((other for other in right if check(row, other)), None)
            if pair is not None:
                left.remove(row)
                right.remove(pair)
    return left, right


def _equal(a: PrescriptionRow, b: PrescriptionRow) -> bool:
    return a == b


def _alike(a: PrescriptionRow, b: PrescriptionRow) -> bool:
    return (
        match_key(a.exam_name) == match_key(b.exam_name)
        and (a.eye is None or b.eye is None or a.eye == b.eye)
        and (a.prescribed_on is None or b.prescribed_on is None or a.prescribed_on == b.prescribed_on)
    )
