"""복사한 글자에서 등록번호만 읽는다. 아미스 화면을 몰라도 쓸 수 있다."""

import re
from collections.abc import Callable

from ..core.ports import Capability, PatientHint
from .manual import ManualAdapter


class ClipboardAdapter(ManualAdapter):
    key = "clipboard"
    label = "복사한 번호 권하기"
    capabilities = frozenset({Capability.READ_PATIENT})

    def __init__(self, read_text: Callable[[], str], digits: int) -> None:
        self._read_text = read_text
        self._digits = digits

    def read_patient(self) -> PatientHint | None:
        """복사한 것이 등록번호 하나일 때만. 긴 글에 섞인 숫자는 다른 번호일 수 있어 쓰지 않는다."""
        number = re.sub(r"\s", "", self._read_text())
        if re.fullmatch(rf"[0-9]{{{self._digits}}}", number) is None:
            return None
        return PatientHint(patient_no=number, source="복사한 번호")
