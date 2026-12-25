"""이 PC 와 아미스 연결 부품 사이. 부품이 어떤 오류를 내도 프로그램은 계속 돈다."""

import logging

from PySide6.QtCore import QObject, Signal

from ..core.ports import AdapterHealth, AmisAdapter, AmisSignal, PatientHint

log = logging.getLogger(__name__)
BROKEN = AdapterHealth(ok=False, message="아미스 연결 부품에 문제가 생겼습니다.")


class AmisLink(QObject):
    # 부품이 다른 실행 흐름에서 보내도 Qt 가 화면 쪽 차례에 맞춰 전달한다
    arrived = Signal(AmisSignal)
    health_changed = Signal(AdapterHealth)

    def __init__(self) -> None:
        super().__init__()
        self._adapter: AmisAdapter | None = None
        self.health = AdapterHealth(ok=True)

    def use(self, adapter: AmisAdapter) -> None:
        self.close()
        self._adapter = adapter
        try:
            adapter.start(self.arrived.emit)
        except Exception:
            log.exception("아미스 연결을 시작하지 못했습니다")
            self._adapter = None
            self._set(BROKEN)
        else:
            self.check()

    def close(self) -> None:
        if self._adapter is not None:
            try:
                self._adapter.stop()
            except Exception:
                log.exception("아미스 연결을 끝내지 못했습니다")
            self._adapter = None

    def check(self) -> None:
        if self._adapter is None:
            return
        try:
            self._set(self._adapter.health())
        except Exception:
            log.exception("아미스 연결 상태를 확인하지 못했습니다")
            self._set(BROKEN)

    def _set(self, health: AdapterHealth) -> None:
        if health != self.health:
            self.health = health
            self.health_changed.emit(health)

    def read_patient(self) -> PatientHint | None:
        if self._adapter is None:
            return None
        try:
            return self._adapter.read_patient()
        except Exception:
            log.exception("아미스에서 환자를 읽지 못했습니다")
            return None
