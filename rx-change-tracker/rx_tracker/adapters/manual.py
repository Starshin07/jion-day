"""아미스를 읽지 않는다. 다른 부품은 이것을 바탕으로 읽을 수 있는 것만 더한다."""

from ..core.ports import AdapterHealth, Capability, PatientHint, SignalHandler


class ManualAdapter:
    key = "manual"
    label = "직접 입력"
    capabilities: frozenset[Capability] = frozenset()

    def start(self, on_signal: SignalHandler) -> None:
        pass

    def stop(self) -> None:
        pass

    def health(self) -> AdapterHealth:
        return AdapterHealth(ok=True)

    def read_patient(self) -> PatientHint | None:
        return None
