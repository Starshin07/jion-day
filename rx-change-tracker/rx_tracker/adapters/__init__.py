"""아미스 연결 부품. 모두 core.ports.AmisAdapter 모양을 따르고, 여기만 바꾸면 연결 방식이 바뀐다.

manual.py         읽지 않음. 모두 사람이 적고 누른다
clipboard.py      아미스에서 복사한 등록번호를 새 요청에 권한다 (기본)
screen.py         화면 읽기. 실제 아미스 화면을 받으면 여기와 profile.py 를 채운다
mock.py           연습용 가짜 아미스
prescriptions.py  읽은 처방목록을 앞의 것과 견주어 바뀐 처방을 찾는다. 읽는 방법과 상관없이 쓴다
"""

from collections.abc import Callable
from dataclasses import dataclass

from ..core.ports import AmisAdapter
from .clipboard import ClipboardAdapter
from .manual import ManualAdapter
from .screen import ScreenAdapter


@dataclass(frozen=True, slots=True)
class AdapterChoice:
    key: str
    label: str
    note: str
    ready: bool = True


CHOICES = (
    AdapterChoice(
        ClipboardAdapter.key,
        ClipboardAdapter.label,
        "아미스에서 등록번호를 복사(Ctrl+C)하고 새 요청을 열면 그 번호를 권합니다.",
    ),
    AdapterChoice(ManualAdapter.key, ManualAdapter.label, "번호를 직접 적습니다."),
    AdapterChoice(
        ScreenAdapter.key,
        ScreenAdapter.label,
        "아미스 화면을 받은 뒤 만듭니다.",
        ready=False,
    ),
)
DEFAULT = ClipboardAdapter.key


def build(key: str, read_clipboard: Callable[[], str], digits: int) -> AmisAdapter:
    """고른 연결 방식의 부품. 모르는 이름이거나 아직 쓸 수 없으면 기본 방식."""
    if key == ManualAdapter.key:
        return ManualAdapter()
    return ClipboardAdapter(read_clipboard, digits)
