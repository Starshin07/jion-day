"""문구 카드. 카드를 차례로 누르면 글이 이어져, 자판을 거의 쓰지 않고 문장을 만든다."""

from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ..core.catalog import CatalogService
from ..core.model import CatalogKind, Ticket
from ..core.roles import Station
from ..core.text import clean
from . import texts
from .catalog_dialog import CatalogDialog
from .dialogs import Dialog, ticket_panel
from .theme import Theme
from .widgets import FlowLayout, button, clear_layout, label


class PhrasePad(QWidget):
    """글 칸과 그 아래의 카드들. 메모 창과 문구 창이 함께 쓴다."""

    def __init__(
        self, catalog: CatalogService, station: Station, theme: Theme, ticket: Ticket | None = None
    ) -> None:
        super().__init__()
        self._catalog = catalog
        self._station = station
        self._theme = theme
        self._extra = texts.ticket_phrases(ticket) if ticket else []
        self.edit = QLineEdit()
        self.edit.setObjectName("phrase")
        self.edit.setPlaceholderText("카드를 누르거나 직접 적어 주세요")
        self._cards = FlowLayout()
        self._extra_cards = FlowLayout()

        tools = QHBoxLayout()
        tools.addWidget(button("하나 지우기", self.remove_last, "quiet"))
        tools.addWidget(button("모두 지우기", self.clear, "quiet"))
        tools.addStretch(1)
        tools.addWidget(button("카드 고치기", self.manage, "quiet"))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(9)
        layout.addWidget(self.edit)
        layout.addLayout(tools)
        if self._extra:
            layout.addWidget(label("이 환자", "section"))
            layout.addLayout(self._extra_cards)
            for text in self._extra:
                self._extra_cards.addWidget(self._card(text))
            layout.addWidget(label("자주 쓰는 문구", "section"))
        layout.addLayout(self._cards)
        self.reload()

    @property
    def _phrases(self) -> list[str]:
        return [item.name for item in self._catalog.items(CatalogKind.PHRASE)]

    def reload(self) -> None:
        clear_layout(self._cards)
        for text in self._phrases:
            self._cards.addWidget(self._card(text))

    def _card(self, text: str) -> QPushButton:
        card = button(text, partial(self.put, text), "card")
        # 눌러도 글 칸의 커서와 끌어서 고른 글이 그대로 남게 한다
        card.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        return card

    def put(self, phrase: str) -> None:
        """커서 자리에 넣고 앞뒤를 한 칸씩 띄운다. 끌어서 고른 글이 있으면 그것을 바꾼다."""
        self.edit.insert("")  # 고른 글을 먼저 지운다
        at = self.edit.cursorPosition()
        before, after = self.edit.text()[:at], self.edit.text()[at:]
        front = " " if before and not before.endswith(" ") else ""
        back = " " if after and not after.startswith(" ") else ""
        self.edit.insert(front + phrase + back)
        self.edit.setFocus()

    def remove_last(self) -> None:
        self.edit.setText(texts.drop_last(self.edit.text(), [*self._extra, *self._phrases]))
        self.edit.setFocus()

    def clear(self) -> None:
        self.edit.clear()
        self.edit.setFocus()

    def manage(self) -> None:
        editor = CatalogDialog(
            self._catalog, self._station, self._theme, kinds=(CatalogKind.PHRASE,)
        )
        editor.setModal(True)
        editor.finished.connect(self.reload)
        editor.show()


class PhraseDialog(Dialog):
    def __init__(
        self, catalog: CatalogService, station: Station, theme: Theme, ticket: Ticket | None = None
    ) -> None:
        super().__init__("문구 만들기", "복사", theme, width=560)
        if ticket:
            self.body.addWidget(ticket_panel(ticket, theme))
        self.pad = PhrasePad(catalog, station, theme, ticket)
        self.body.addWidget(self.pad)
        self.pad.edit.setFocus()

    @property
    def text(self) -> str:
        return clean(self.pad.edit.text())

    def missing(self) -> str:
        return "" if self.text else "복사할 문구가 없습니다."


class MemoDialog(Dialog):
    def __init__(
        self, catalog: CatalogService, station: Station, ticket: Ticket, theme: Theme
    ) -> None:
        super().__init__("메모", "메모 저장", theme, width=560)
        self.body.addWidget(ticket_panel(ticket, theme))
        self.pad = PhrasePad(catalog, station, theme)
        self.pad.edit.setText(ticket.memo)
        self.pad.edit.setPlaceholderText("예: 3번 검사실 앞에서 대기")
        self.body.addWidget(self.pad)
        self.pad.edit.setFocus()

    @property
    def memo(self) -> str:
        return self.pad.edit.text()
