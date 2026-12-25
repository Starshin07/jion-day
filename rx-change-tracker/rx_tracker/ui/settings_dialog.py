"""설정. '이 PC'는 누구나, '모든 PC'는 접수대에서만 고친다. '저장'을 눌러야 바뀐다."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from functools import partial
from typing import Protocol

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItemModel
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QStackedWidget,
    QWidget,
)

from ..adapters import CHOICES
from ..core.errors import InvalidInput
from ..core.fsm import Status
from ..core.messages import DEFAULT_TEMPLATE, SLOTS, compose_request
from ..core.model import AlertKind, ChangeKind, Eye, RxChange, Ticket
from ..core.settings import SharedSettings
from .dialogs import Dialog
from .hotkey import COMBOS
from .local_settings import SCALES, LocalSettings
from .theme import Theme
from .widgets import Combo, FlowLayout, button, choice, label, picked

class AddRow(Protocol):
    def __call__(self, title: str, control: QWidget, note: str | QLabel = "") -> None: ...


BRIGHTNESS = {"dark": "어둡게", "light": "밝게"}
TONES = {
    "새 요청": AlertKind.NEW_REQUEST,
    "처방 완료": AlertKind.RX_CHANGED,
    "변경 불가": AlertKind.REJECTED,
    "지연": AlertKind.OVERDUE,
}


class SettingsDialog(Dialog):
    def __init__(
        self,
        local: LocalSettings,
        shared: SharedSettings | None,
        play: Callable[[AlertKind], object],
        theme: Theme,
        practice: bool = False,
    ) -> None:
        """shared 가 None 이면 '모든 PC' 는 보이지 않는다. 연습 창은 늘 가짜 아미스를 쓴다."""
        super().__init__("설정", "저장", theme, width=640)
        self._local = local
        self._shared = shared
        self.pages = QStackedWidget()
        self._add_tabs(shared is not None)
        self.pages.addWidget(self._this_pc(play, practice))
        if shared is not None:
            self.pages.addWidget(self._every_pc(shared))
        self.body.addWidget(self.pages)
        self.dismiss.setFocus()

    def _add_tabs(self, both: bool) -> None:
        line = QHBoxLayout()
        self.tabs = QButtonGroup(self)
        for index, text in enumerate(("이 PC", "모든 PC") if both else ("이 PC",)):
            tab = choice(text, "tab")
            self.tabs.addButton(tab, index)
            line.addWidget(tab)
        self.tabs.buttons()[0].setChecked(True)
        self.tabs.idClicked.connect(self.pages.setCurrentIndex)
        line.addStretch(1)
        self.body.addLayout(line)

    @staticmethod
    def _page() -> tuple[QWidget, AddRow]:
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(7)
        grid.setColumnStretch(1, 1)
        grid.setAlignment(Qt.AlignmentFlag.AlignTop)

        def add(title: str, control: QWidget, note: str | QLabel = "") -> None:
            row = grid.rowCount()
            grid.addWidget(label(title, "section"), row, 0)
            grid.addWidget(control, row, 1)
            if note:
                text = note if isinstance(note, QLabel) else label(note, "hint", wrap=True)
                text.setContentsMargins(0, 0, 0, 8)
                grid.addWidget(text, row + 1, 1)

        return page, add

    def _options(self, texts: dict[str, str], now: str) -> tuple[QWidget, QButtonGroup]:
        holder = QWidget()
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 0, 0, 0)
        group = QButtonGroup(self)
        for key, text in texts.items():
            option = choice(text)
            option.setProperty("key", key)
            option.setChecked(key == now)
            group.addButton(option)
            line.addWidget(option)
        if group.checkedButton() is None:
            group.buttons()[0].setChecked(True)
        line.addStretch(1)
        return holder, group

    @staticmethod
    def _combo(items: dict[object, str], now: object) -> Combo:
        combo = Combo()
        for value, text in items.items():
            combo.addItem(text, value)
        combo.setCurrentIndex(max(0, list(items).index(now) if now in items else 0))
        return combo

    # --- 이 PC ---------------------------------------------------------------

    def _this_pc(self, play: Callable[[AlertKind], object], practice: bool) -> QWidget:
        page, add = self._page()
        row, self.scale = self._options(SCALES_TEXT, str(self._local.scale))
        add("글자 크기", row)
        row, self.brightness = self._options(BRIGHTNESS, self._local.theme)
        add("화면 밝기", row)

        sounds = QWidget()
        line = QHBoxLayout(sounds)
        line.setContentsMargins(0, 0, 0, 0)
        self.sound = QCheckBox("켜기")
        self.sound.setChecked(self._local.sound)
        line.addWidget(self.sound)
        line.addSpacing(10)
        line.addWidget(label("들어 보기", "muted"))
        for text, kind in TONES.items():
            line.addWidget(button(text, partial(play, kind), "quiet"))
        line.addStretch(1)
        add("알림 소리", sounds)

        self.short_number = QCheckBox("끝 네 자리만 보이기")
        self.short_number.setChecked(not self._local.full_number)
        add("등록번호", self.short_number, "목록과 확인 창에 적용됩니다. 환자가 화면을 볼 수 있는 자리에서 켜세요.")

        self.amis = self._combo(
            {c.key: c.label if c.ready else f"{c.label} (준비 중)" for c in CHOICES}, self._local.amis
        )
        model = self.amis.model()
        assert isinstance(model, QStandardItemModel)
        for index, option in enumerate(CHOICES):
            model.item(index).setEnabled(option.ready)
        self._amis_note = label("", "hint", wrap=True)
        self.amis.currentIndexChanged.connect(lambda: self._show_amis_note())
        self._show_amis_note()

        self.hotkey = self._combo(
            {"": "쓰지 않음", **{key: text for key, (text, _, _) in COMBOS.items()}},
            self._local.hotkey,
        )
        if practice:
            return page
        add("아미스 연결", self.amis, self._amis_note)
        add(
            "단축키",
            self.hotkey,
            "아미스를 보는 중에 누르면 새 요청이 열립니다. 접수대와 간호사는 문구 만들기가 열립니다.",
        )
        return page

    def _show_amis_note(self) -> None:
        self._amis_note.setText(CHOICES[self.amis.currentIndex()].note)

    @property
    def local(self) -> LocalSettings:
        return replace(
            self._local,
            scale=float(picked(self.scale).property("key")),
            theme=str(picked(self.brightness).property("key")),
            sound=self.sound.isChecked(),
            full_number=not self.short_number.isChecked(),
            amis=str(self.amis.currentData()),
            hotkey=str(self.hotkey.currentData()),
        )

    # --- 모든 PC -------------------------------------------------------------

    def _every_pc(self, shared: SharedSettings) -> QWidget:
        page, add = self._page()

        def numbers(options: tuple[int, ...], unit: str, now: int) -> Combo:
            return self._combo({n: f"{n}{unit}" for n in sorted({*options, now})}, now)

        self.overdue = numbers((3, 5, 7, 10, 15, 20, 30), "분", shared.overdue_minutes)
        add("지연으로 보는 시간", self.overdue, "한 단계에 이만큼 머물면 '지연'으로 알립니다.")
        self.repeat = numbers((3, 5, 10, 15), "분마다", shared.repeat_minutes)
        add("다시 알리는 간격", self.repeat, "지연 알림을 '확인'할 때까지 다시 울립니다.")
        self.keep = numbers((1, 3, 7, 14), "일", shared.keep_days)
        add("끝난 요청 보관", self.keep, "지나면 환자 정보와 함께 지웁니다. 백업도 같은 기간 둡니다.")
        self.auto = QCheckBox("모두 확인된 때만 바로 '처방 완료'로 바꾸기")
        self.auto.setChecked(shared.auto_apply_signals)
        add(
            "아미스 자동 반영",
            self.auto,
            "꺼 두면 항상 먼저 묻습니다. 켜도 눈, 날짜, 기존 처방 취소 중 하나라도 확실하지 않으면 묻습니다. "
            "화면 읽기가 준비된 뒤에 쓰입니다.",
        )

        holder = QWidget()
        flow = FlowLayout(6)
        holder.setLayout(flow)
        self.template = QLineEdit(shared.message_template)
        for slot in SLOTS:
            flow.addWidget(button(slot, partial(self._insert, f"{{{slot}}}"), "choice"))
        flow.addWidget(
            button("처음 문구로", partial(self.template.setText, DEFAULT_TEMPLATE), "quiet")
        )
        self.preview = label("", "hint", wrap=True)
        self.template.textChanged.connect(lambda: self._show_preview())
        self._show_preview()
        add("아미스 문구", self.template)
        add("넣을 칸", holder)
        add("미리 보기", self.preview)
        return page

    def _insert(self, slot: str) -> None:
        self.template.insert(slot)
        self.template.setFocus()

    def _show_preview(self) -> None:
        self.preview.setText(compose_request(_example(), self.template.text()))

    @property
    def shared(self) -> SharedSettings | None:
        if self._shared is None:
            return None
        return SharedSettings(
            overdue_minutes=self.overdue.currentData(),
            repeat_minutes=self.repeat.currentData(),
            keep_days=self.keep.currentData(),
            message_template=self.template.text(),
            auto_apply_signals=self.auto.isChecked(),
        )

    def missing(self) -> str:
        shared = self.shared
        if shared is not None:
            try:
                shared.checked()
            except InvalidInput as error:
                self.tabs.buttons()[1].click()
                return str(error)
        return ""


SCALES_TEXT = {str(scale): text for scale, text in SCALES.items()}


def _example() -> Ticket:
    at = datetime(2026, 1, 2, 9, 30)
    change = RxChange("SPECTRALIS OCT", ChangeKind.EYE, "좌안 촬영 불가", Eye.OU, Eye.OD)
    return Ticket("", "12345678", "홍길동", change, "검사자", Status.REQUESTED, at, at)
