"""화면 읽기(글자 인식 또는 윈도우 창 정보). 실제 아미스 화면을 받으면 만든다.

그때 할 일:
1. profile.py 의 AmisProfile 에 창 제목과 읽을 위치를 채운다.
2. start() 에서 아미스 창이 바뀔 때마다 처방목록을 읽어 PrescriptionRow 로 옮긴다.
3. prescriptions.find_change() 가 찾은 것을 on_signal 로 보낸다. (mock.py 의 look() 과 같다)
4. read_patient() 에서 지금 열린 환자를 돌려주고, 그때의 처방목록을 기준으로 기억한다.
5. adapters/__init__.py 의 CHOICES 에서 ready 를 켜고 build() 에 넣는다.

on_signal 은 다른 실행 흐름(thread)에서 불러도 된다. 화면 쪽에서 순서를 맞춘다.
"""

from ..core.ports import AdapterHealth, Capability
from .manual import ManualAdapter
from .profile import AmisProfile


class ScreenAdapter(ManualAdapter):
    key = "screen"
    label = "화면 읽기"
    capabilities = frozenset({Capability.READ_PATIENT, Capability.DETECT_STATUS})

    def __init__(self, profile: AmisProfile | None = None) -> None:
        self._profile = profile

    def health(self) -> AdapterHealth:
        return AdapterHealth(ok=False, message="아미스 화면 정보가 아직 없습니다.")
