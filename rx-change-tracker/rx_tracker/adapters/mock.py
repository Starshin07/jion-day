"""연습용 가짜 아미스. 실제 아미스의 모양이 아니라, 처방이 바뀌는 여러 경우를 흉내 낸다."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, timedelta

from ..core.fsm import Trigger
from ..core.model import EYE_LABEL, Eye
from ..core.ports import AdapterHealth, AmisSignal, Capability, PatientHint, SignalHandler
from .manual import ManualAdapter
from .prescriptions import PrescriptionRow, find_change

# 지어낸 이름과 번호. 실제 환자를 넣지 않는다
PEOPLE = (
    ("99000001", "가연습", "SPECTRALIS OCT"),
    ("99000002", "나연습", "SPECTRALIS OCT"),
    ("99000003", "다연습", "시야검사"),
    ("99000004", "라연습", "SPECTRALIS OCT"),
    ("99000005", "마연습", "시야검사"),
)


@dataclass(slots=True)
class MockPatient:
    no: str
    name: str
    exam_name: str
    rows: list[PrescriptionRow]


class MockAmis:
    """가짜 아미스의 내용. 환자는 모두 양안 처방으로 시작한다."""

    def __init__(self, today: Callable[[], date]) -> None:
        self._today = today
        self.on_look: Callable[[], None] | None = None
        self.connected = True
        self.blurry = False
        self.reset()

    def reset(self) -> None:
        self.patients = [
            MockPatient(no, name, exam, [PrescriptionRow(exam, Eye.OU, self._today())])
            for no, name, exam in PEOPLE
        ]
        self.selected = self.patients[0]

    def prescribe(self, eye: Eye, *, keep_original: bool = False, yesterday: bool = False) -> None:
        """대표 간호사가 처방을 바꾼 것처럼 한다."""
        patient = self.selected
        if not keep_original:
            patient.rows = [replace(row, canceled=True) for row in patient.rows]
        on = self._today() - timedelta(days=1 if yesterday else 0)
        patient.rows.append(PrescriptionRow(patient.exam_name, eye, on))

    def look(self) -> None:
        """검사자가 처방목록을 다시 조회한다."""
        if self.on_look is not None:
            self.on_look()


class MockAdapter(ManualAdapter):
    key = "mock"
    label = "연습용 가짜 아미스"
    capabilities = frozenset({Capability.READ_PATIENT, Capability.DETECT_STATUS})

    def __init__(self, amis: MockAmis) -> None:
        self._amis = amis
        self._before: dict[str, tuple[PrescriptionRow, ...]] = {}
        self._on_signal: SignalHandler | None = None

    def start(self, on_signal: SignalHandler) -> None:
        self._on_signal = on_signal
        self._amis.on_look = self.look

    def stop(self) -> None:
        self._on_signal = None
        self._amis.on_look = None

    def health(self) -> AdapterHealth:
        if self._amis.connected:
            return AdapterHealth(ok=True)
        return AdapterHealth(ok=False, message="아미스 창을 찾을 수 없습니다.")

    def read_patient(self) -> PatientHint | None:
        """등록할 때 보이던 처방을 기준으로 삼는다."""
        if not self._amis.connected:
            return None
        patient = self._amis.selected
        self._before[patient.no] = self._read()
        return PatientHint(patient.no, patient.name, patient.exam_name)

    def look(self) -> None:
        if not self._amis.connected or self._on_signal is None:
            return
        patient, rows = self._amis.selected, self._read()
        change = find_change(self._before.setdefault(patient.no, rows), rows)
        if change is None:
            return
        new = change.new
        eye = EYE_LABEL[new.eye] if new.eye else "눈을 읽지 못함"
        self._on_signal(
            AmisSignal(
                Trigger.CONFIRM_RX,
                self.key,
                confidence=0.6 if self._amis.blurry else 0.99,
                patient_no=patient.no,
                exam_name=new.exam_name,
                eye_after=new.eye,
                prescribed_on=new.prescribed_on,
                original_canceled=change.original_canceled,
                raw_text=f"{new.prescribed_on} {new.exam_name} {eye}",
            )
        )

    def _read(self) -> tuple[PrescriptionRow, ...]:
        rows = self._amis.selected.rows
        if self._amis.blurry:
            return tuple(row if row.canceled else replace(row, eye=None) for row in rows)
        return tuple(rows)
