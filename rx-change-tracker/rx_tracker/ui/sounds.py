"""알림음. 음원 파일을 따로 담지 않고 처음 켤 때 만든다."""

import logging
import math
import struct
import sys
import wave
from enum import StrEnum
from pathlib import Path

from ..core.model import AlertKind

log = logging.getLogger(__name__)
RATE = 22050


class Tone(StrEnum):
    LIGHT = "light"
    LOW = "low"
    CLEAR = "clear"
    CAUTION = "caution"


# (높이 Hz, 길이 초). 0 은 쉼
NOTES: dict[Tone, tuple[tuple[float, float], ...]] = {
    Tone.LIGHT: ((880, 0.22),),
    Tone.LOW: ((392, 0.2), (294, 0.35)),
    Tone.CLEAR: ((784, 0.16), (1175, 0.4)),
    Tone.CAUTION: ((988, 0.14), (0, 0.07), (988, 0.14), (0, 0.07), (988, 0.3)),
}

# 여러 알림이 한꺼번에 오면 뒤에 있는(더 급한) 소리 하나만 낸다
URGENCY = (Tone.LIGHT, Tone.LOW, Tone.CLEAR, Tone.CAUTION)


def tone_of(kind: AlertKind) -> Tone:
    return {
        AlertKind.RX_CHANGED: Tone.CLEAR,
        AlertKind.REJECTED: Tone.LOW,
        AlertKind.OVERDUE: Tone.CAUTION,
    }.get(kind, Tone.LIGHT)


def write_tone(tone: Tone, path: Path) -> None:
    samples: list[int] = []
    for pitch, seconds in NOTES[tone]:
        count = int(RATE * seconds)
        for i in range(count):
            # 딱 끊기는 잡음이 나지 않게 처음은 빠르게 커지고 끝은 서서히 작아진다
            volume = min(1.0, i / 200) * math.exp(-4 * i / count) * min(1.0, (count - i) / 200)
            samples.append(int(14000 * volume * math.sin(2 * math.pi * pitch * i / RATE)))
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(struct.pack(f"<{len(samples)}h", *samples))


class SoundPlayer:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def play(self, kinds: list[AlertKind]) -> Tone:
        tone = max((tone_of(kind) for kind in kinds), key=URGENCY.index)
        path = self._folder / f"{tone}.wav"
        try:
            if not path.exists():
                self._folder.mkdir(parents=True, exist_ok=True)
                write_tone(tone, path)
            if sys.platform == "win32":
                import winsound

                winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
        except (OSError, RuntimeError):
            log.exception("알림음을 내지 못했습니다")  # 화면 깜빡임은 그대로 동작한다
        return tone
