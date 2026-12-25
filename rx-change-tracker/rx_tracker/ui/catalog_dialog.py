"""검사·사유·직원·문구 목록 고치기. 문구 카드만은 어느 PC 에서나 고친다."""

from collections.abc import Callable

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from ..core.catalog import CatalogService
from ..core.errors import TrackerError
from ..core.model import CatalogItem, CatalogKind
from ..core.roles import Station
from .dialogs import Dialog
from .theme import Theme
from .widgets import Combo, EnterLineEdit, button, choice, label, picked

TABS = {
    CatalogKind.EXAM: "검사",
    CatalogKind.REASON: "자주 쓰는 사유",
    CatalogKind.STAFF: "직원",
    CatalogKind.PHRASE: "문구 카드",
}


class CatalogDialog(Dialog):
    def __init__(
        self,
        catalog: CatalogService,
        station: Station,
        theme: Theme,
        kinds: tuple[CatalogKind, ...] = tuple(TABS),
    ) -> None:
        super().__init__("목록 관리", "닫기", theme, width=560)
        self.dismiss.hide()
        self._catalog = catalog
        self._station = station

        tabs = QHBoxLayout()
        self.tabs = QButtonGroup(self)
        for kind in kinds:
            tab = choice(TABS[kind], "tab")
            tab.setProperty("kind", str(kind))
            self.tabs.addButton(tab)
            tabs.addWidget(tab)
        tabs.addStretch(1)
        self.tabs.buttons()[0].setChecked(True)
        self.tabs.buttonClicked.connect(lambda: self._show())

        self.exam = Combo()
        self.exam.currentIndexChanged.connect(lambda: self._show_items())

        self.listing = QListWidget()
        self.listing.setMinimumHeight(260)
        self.listing.currentRowChanged.connect(lambda: self._selection_changed())
        side = QVBoxLayout()
        self.up = button("위로", lambda: self._move(-1))
        self.down = button("아래로", lambda: self._move(1))
        self.hide_or_show = button("숨기기", self._hide_or_show)
        for widget in (self.up, self.down, self.hide_or_show):
            side.addWidget(widget)
        side.addStretch(1)
        middle = QHBoxLayout()
        middle.addWidget(self.listing, 1)
        middle.addLayout(side)

        self.edit = EnterLineEdit()
        self.edit.returnPressed.connect(self._add)
        self.add = button("추가", self._add)
        self.rename = button("고른 것의 이름 바꾸기", self._rename)
        bottom = QHBoxLayout()
        bottom.addWidget(self.edit, 1)
        bottom.addWidget(self.add)
        bottom.addWidget(self.rename)

        self.body.addLayout(tabs)
        self.body.addWidget(self.exam)
        self.body.addLayout(middle)
        self.body.addLayout(bottom)
        if kinds != (CatalogKind.PHRASE,):
            self.body.addWidget(
                label("숨긴 것은 고를 때 나오지 않습니다. 지난 기록의 이름은 바뀌지 않습니다.", "hint", True)
            )
        self._show()

    @property
    def kind(self) -> CatalogKind:
        return CatalogKind(picked(self.tabs).property("kind"))

    @property
    def _parent(self) -> int | None:
        if self.kind != CatalogKind.REASON:
            return None
        parent = self.exam.currentData()
        return int(parent) if parent is not None else None

    @property
    def _selected(self) -> CatalogItem | None:
        row = self.listing.currentRow()
        return self._items[row] if 0 <= row < len(self._items) else None

    def _show(self) -> None:
        self.problem.setText("")
        self.edit.clear()
        self.edit.setPlaceholderText(f"새 {TABS[self.kind]} 이름")
        self.exam.setVisible(self.kind == CatalogKind.REASON)
        self.exam.blockSignals(True)
        keep = self.exam.currentIndex()
        self.exam.clear()
        for item in self._catalog.items(CatalogKind.EXAM, include_hidden=True):
            self.exam.addItem(item.name, item.id)
        self.exam.setCurrentIndex(max(0, keep))
        self.exam.blockSignals(False)
        self._show_items()

    def _show_items(self, select: int | None = None) -> None:
        self._items = self._catalog.items(self.kind, self._parent, include_hidden=True)
        self.listing.clear()
        for item in self._items:
            row = QListWidgetItem(f"{item.name}  (숨김)" if item.hidden else item.name)
            if item.hidden:
                row.setForeground(QColor(self.theme.muted))
            self.listing.addItem(row)
        for index, item in enumerate(self._items):
            if item.id == select:
                self.listing.setCurrentRow(index)
        self._selection_changed()

    def _selection_changed(self) -> None:
        item, row = self._selected, self.listing.currentRow()
        self.up.setEnabled(item is not None and row > 0)
        self.down.setEnabled(item is not None and row < len(self._items) - 1)
        self.hide_or_show.setEnabled(item is not None)
        if self.kind == CatalogKind.PHRASE:
            self.hide_or_show.setText("지우기")
        else:
            self.hide_or_show.setText("다시 보이기" if item and item.hidden else "숨기기")
        self.rename.setEnabled(item is not None)

    def _run(self, command: Callable[[], CatalogItem | None], select: int | None = None) -> None:
        try:
            result = command()
        except TrackerError as error:
            self.problem.setText(str(error))
            self._show_items(select)
            return
        self.problem.setText("")
        self._show_items(result.id if result else select)

    def _add(self) -> None:
        name, selected = self.edit.text(), self._selected
        self._run(
            lambda: self._catalog.add(self._station, self.kind, name, self._parent),
            selected.id if selected else None,
        )
        if not self.problem.text():
            self.edit.clear()

    def _rename(self) -> None:
        item, name = self._selected, self.edit.text()
        if item is None:
            return
        self._run(lambda: self._catalog.rename(self._station, item.id, name), item.id)
        if not self.problem.text():
            self.edit.clear()

    def _hide_or_show(self) -> None:
        item = self._selected
        if item is None:
            return
        if item.kind == CatalogKind.PHRASE:
            self._run(lambda: self._catalog.remove(self._station, item.id))
        else:
            self._run(
                lambda: self._catalog.set_hidden(self._station, item.id, not item.hidden), item.id
            )

    def _move(self, step: int) -> None:
        item, row = self._selected, self.listing.currentRow()
        if item is None:
            return
        ids = [i.id for i in self._items]
        ids.insert(row + step, ids.pop(row))
        self._run(lambda: self._catalog.reorder(self._station, ids), item.id)

