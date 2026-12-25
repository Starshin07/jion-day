"""연습용 가짜 아미스 창. 처방을 바꾸고 조회하는 여러 경우를 단추로 만들어 본다."""

from functools import partial

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QListWidget,
    QVBoxLayout,
    QWidget,
)

from ..adapters.mock import MockAmis
from ..core.model import EYE_LABEL, Eye
from ..core.roles import ROLE_LABEL, Role
from .theme import Theme, style_sheet
from .widgets import app_icon, button, label


class MockWindow(QWidget):
    skipped = Signal(int)  # 연습 시계를 이만큼(분) 빨리 보낸다
    seat_wanted = Signal(Role)
    ended = Signal()

    def __init__(self, amis: MockAmis, theme: Theme) -> None:
        super().__init__()
        self._amis = amis
        self._finished = False
        self.setObjectName("page")
        self.setWindowTitle("연습용 가짜 아미스 (연습)")
        self.setWindowIcon(app_icon())
        self.setStyleSheet(style_sheet(theme))
        self.setMinimumWidth(round(640 * theme.scale))

        self.patients = QListWidget()
        self.patients.setFixedHeight(round(180 * theme.scale))
        self.patients.currentRowChanged.connect(self._select)
        self.rows = QListWidget()
        self.rows.setFixedHeight(round(180 * theme.scale))

        for widget in (self.patients, self.rows):
            widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        lists = QHBoxLayout()
        lists.setSpacing(14)
        for title, widget, share in (("환자", self.patients, 1), ("처방목록", self.rows, 2)):
            column = QVBoxLayout()
            column.addWidget(label(title, "section"))
            column.addWidget(widget)
            lists.addLayout(column, share)

        change = QHBoxLayout()
        for eye in (Eye.OD, Eye.OS, Eye.OU):
            change.addWidget(button(f"{EYE_LABEL[eye]}으로", partial(self._prescribe, eye)))
        change.addStretch(1)
        self.keep_original = QCheckBox("기존 처방을 취소하지 않음")
        self.yesterday = QCheckBox("어제 날짜로 처방")
        odd = QHBoxLayout()
        odd.addWidget(self.keep_original)
        odd.addWidget(self.yesterday)
        odd.addStretch(1)

        self.blurry = QCheckBox("글자가 흐려 눈을 못 읽음")
        self.blurry.toggled.connect(lambda on: setattr(amis, "blurry", on))
        self.lost = QCheckBox("아미스 연결 끊김")
        self.lost.toggled.connect(lambda on: setattr(amis, "connected", not on))
        reading = QHBoxLayout()
        reading.addWidget(button("처방목록 다시 조회", amis.look, "primary"))
        reading.addWidget(self.blurry)
        reading.addWidget(self.lost)
        reading.addStretch(1)

        seats = QHBoxLayout()
        for role in (Role.EXAMINER, Role.RECEPTION, Role.NURSE):
            seats.addWidget(button(ROLE_LABEL[role], partial(self.seat_wanted.emit, role)))
        seats.addStretch(1)

        bottom = QHBoxLayout()
        bottom.addWidget(button("시간 5분 보내기", lambda: self.skipped.emit(5)))
        bottom.addStretch(1)
        bottom.addWidget(button("처방을 처음으로", self._reset, "quiet"))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(label("연습용 가짜 아미스", "heading"))
        layout.addWidget(
            label(
                "실제 아미스가 아니며 환자도 지어낸 것입니다. 이 창을 닫으면 연습이 끝나고 연습 기록은 "
                "모두 지워집니다.",
                "hint",
                wrap=True,
            )
        )
        layout.addWidget(label("함께 볼 연습 창", "section"))
        layout.addLayout(seats)
        layout.addLayout(lists)
        layout.addWidget(label("간호사가 하는 일: 처방 바꾸기", "section"))
        layout.addLayout(change)
        layout.addLayout(odd)
        layout.addWidget(label("검사자가 하는 일: 확인하기", "section"))
        layout.addLayout(reading)
        layout.addSpacing(4)
        layout.addLayout(bottom)
        self._fill()

    def finish(self) -> None:
        self._finished = True
        self.close()
        self.deleteLater()

    def closeEvent(self, event: QCloseEvent) -> None:
        super().closeEvent(event)
        if not self._finished:
            self._finished = True
            self.ended.emit()

    def _fill(self) -> None:
        self.patients.clear()
        self.patients.addItems([f"{p.name}   {p.no}" for p in self._amis.patients])
        self.patients.setCurrentRow(self._amis.patients.index(self._amis.selected))

    def _select(self, row: int) -> None:
        if row >= 0:
            self._amis.selected = self._amis.patients[row]
            self._show_rows()

    def _show_rows(self) -> None:
        self.rows.clear()
        for row in self._amis.selected.rows:
            eye = EYE_LABEL[row.eye] if row.eye else ""
            state = "   취소됨" if row.canceled else ""
            self.rows.addItem(f"{row.prescribed_on}   {row.exam_name}   {eye}{state}")

    def _prescribe(self, eye: Eye) -> None:
        self._amis.prescribe(
            eye, keep_original=self.keep_original.isChecked(), yesterday=self.yesterday.isChecked()
        )
        self._show_rows()

    def _reset(self) -> None:
        self._amis.reset()
        self._fill()
