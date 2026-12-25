"""문구 카드. 카드를 차례로 누르면 글이 이어져, 자판을 거의 쓰지 않고 문장을 만든다."""

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ..core.catalog import CatalogService
from ..core.errors import TrackerError
from ..core.model import CatalogItem, CatalogKind, Ticket
from ..core.roles import Station
from ..core.text import clean
from . import texts
from .catalog_dialog import CatalogDialog
from .dialogs import Dialog, ticket_panel
from .theme import Theme
from .widgets import EnterLineEdit, FlowLayout, button, choice, clear_layout, label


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
        self._removed = ""
        self.edit = QLineEdit()
        self.edit.setObjectName("phrase")
        self.edit.setPlaceholderText("카드를 누르거나 직접 적어 주세요")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(9)
        layout.addWidget(self.edit)
        writing = QHBoxLayout()
        writing.addWidget(button("글 하나 지우기", self.remove_last, "quiet"))
        writing.addWidget(button("글 모두 지우기", self.clear, "quiet"))
        writing.addStretch(1)
        layout.addLayout(writing)
        if self._extra:
            layout.addWidget(label("이 환자", "section"))
            extra = FlowLayout()
            for text in self._extra:
                extra.addWidget(self._card(text, partial(self.put, text)))
            layout.addLayout(extra)
        layout.addLayout(self._tools())
        layout.addWidget(self._adding_row())
        self._cards = FlowLayout()
        layout.addLayout(self._cards)
        self.note = label("", "hint", wrap=True)
        self.restore = button("", self._restore, "choice")
        layout.addWidget(self.note)
        layout.addWidget(self.restore, 0, Qt.AlignmentFlag.AlignLeft)
        self.reload()

    # --- 만들기 --------------------------------------------------------------

    def _tools(self) -> QHBoxLayout:
        line = QHBoxLayout()
        line.addWidget(label("문구 카드", "section"))
        line.addStretch(1)
        self.adding = choice("카드 추가", "tab")
        self.adding.toggled.connect(self._adding_changed)
        self.removing = choice("카드 지우기", "tab")
        self.removing.toggled.connect(self._removing_changed)
        line.addWidget(self.adding)
        line.addWidget(self.removing)
        line.addWidget(button("순서, 이름 바꾸기", self.manage, "tab"))
        return line

    def _adding_row(self) -> QWidget:
        self._new_row = QWidget()
        line = QHBoxLayout(self._new_row)
        line.setContentsMargins(0, 0, 0, 0)
        self.new = EnterLineEdit()
        self.new.setPlaceholderText("새 카드에 넣을 문구. Enter를 누르면 추가됩니다")
        self.new.returnPressed.connect(self._add)
        line.addWidget(self.new, 1)
        line.addWidget(button("추가", self._add))
        self._new_row.hide()
        return self._new_row

    def _card(self, text: str, on_click: Callable[[], object]) -> QPushButton:
        card = button(text, on_click, "card")
        # 눌러도 글 칸의 커서와 끌어서 고른 글이 그대로 남게 한다
        card.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        return card

    def reload(self) -> None:
        clear_layout(self._cards)
        removing = self.removing.isChecked()
        self._phrases = self._catalog.items(CatalogKind.PHRASE)
        for item in self._phrases:
            if removing:
                card = self._card(f"✕ {item.name}", partial(self._remove, item))
                card.setProperty("removing", True)
            else:
                card = self._card(item.name, partial(self.put, item.name))
            self._cards.addWidget(card)
        self._say("지울 카드를 누르세요. 모든 PC에서 지워집니다." if removing else "")

    def _say(self, text: str, problem: bool = False) -> None:
        self.note.setStyleSheet(f"color: {self._theme.overdue};" if problem else "")
        self.note.setText(text)
        self.note.setVisible(bool(text))
        self.restore.setText(f"방금 지운 '{self._removed}' 되살리기")
        self.restore.setVisible(bool(self._removed) and self.removing.isChecked())

    # --- 글 만들기 -----------------------------------------------------------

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
        cards = [*self._extra, *(item.name for item in self._phrases)]
        self.edit.setText(texts.drop_last(self.edit.text(), cards))
        self.edit.setFocus()

    def clear(self) -> None:
        self.edit.clear()
        self.edit.setFocus()

    # --- 카드 고치기 ---------------------------------------------------------

    def _adding_changed(self, on: bool) -> None:
        self.adding.setText("추가 마침" if on else "카드 추가")
        self._new_row.setVisible(on)
        if on:
            self.removing.setChecked(False)
            self.new.setFocus()
        else:
            self.new.clear()
            self._say("")
            self.edit.setFocus()

    def _removing_changed(self, on: bool) -> None:
        self.removing.setText("지우기 마침" if on else "카드 지우기")
        if on:
            self.adding.setChecked(False)
        self._removed = ""
        self.reload()

    def _run(self, command: Callable[[], CatalogItem], removed: str = "") -> bool:
        try:
            command()
        except TrackerError as error:
            self._removed = ""
            self.reload()
            self._say(str(error), problem=True)
            return False
        self._removed = removed
        self.reload()
        return True

    def _add(self) -> None:
        """이어서 여러 개를 넣을 수 있게 칸은 열어 둔다."""
        name = self.new.text()
        if self._run(lambda: self._catalog.add(self._station, CatalogKind.PHRASE, name)):
            self.new.clear()
        self.new.setFocus()

    def _remove(self, item: CatalogItem) -> None:
        self._run(lambda: self._catalog.remove(self._station, item.id), removed=item.name)

    def _restore(self) -> None:
        name = self._removed
        self._run(lambda: self._catalog.add(self._station, CatalogKind.PHRASE, name))

    def manage(self) -> None:
        self.adding.setChecked(False)
        self.removing.setChecked(False)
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
        super().__init__("문구 만들기", "복사", theme, width=580)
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
        super().__init__("메모", "메모 저장", theme, width=580)
        self.body.addWidget(ticket_panel(ticket, theme))
        self.pad = PhrasePad(catalog, station, theme)
        self.pad.edit.setText(ticket.memo)
        self.pad.edit.setPlaceholderText("예: 3번 검사실 앞에서 대기")
        self.body.addWidget(self.pad)
        self.pad.edit.setFocus()

    @property
    def memo(self) -> str:
        return self.pad.edit.text()
