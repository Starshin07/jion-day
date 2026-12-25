"""시각은 중심 PC 의 시계 하나만 쓴다. PC 마다 시계가 달라도 경과 시간이 어긋나지 않는다."""

from datetime import datetime


class SystemClock:
    def now(self) -> datetime:
        return datetime.now().astimezone()
