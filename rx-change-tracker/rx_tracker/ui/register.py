"""빠른 등록. 번호 붙여넣기, 검사, 눈, 사유 순서로 내려가고 Enter 로 등록한다."""

import re
from functools import partial

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..core.catalog import CatalogService
from ..core.model import (
    CHANGE_KIND_LABEL,
    EYE_LABEL,
    CatalogKind,
    ChangeKind,
    Eye,
    RxChange,
    Ticket,
)
from ..core.ports import PatientHint
from ..core.text import clean, match_key
from . import texts
from .dialogs import Dialog
from .theme import Theme
from .widgets import FlowLayout, button, choice, clear_layout, label, paint_eyes, picked


def digits_only(text: str) -> str:
    """아미스에서 복사하면 앞뒤에 빈칸이나 줄바꿈이 딸려 오기도 한다."""
    return re.sub(r"\s", "", clean(text))


class EyeButton(QPushButton):
    """눈 하나를 고르는 큰 단추. 그림에서도 같은 자리의 눈이 칠해진다."""

    def __init__(self, eye: Eye, theme: Theme) -> None:
        super().__init__()
        self.eye = eye
        self._theme = theme
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(EYE_LABEL[eye])

    def sizeHint(self) -> QSize:
        return QSize(round(180 * self._theme.scale), round(88 * self._theme.scale))

    def paintEvent(self, event: QPaintEvent) -> None:
        theme = self._theme
        color = QColor(theme.eye[self.eye])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill = QColor(color)
        fill.setAlpha(45 if self.isChecked() else 0)
        painter.setPen(QPen(color, 3 if self.isChecked() else 1))
        painter.setBrush(fill)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 6, 6)
        if self.hasFocus():
            painter.setPen(QPen(QColor(theme.text), 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(6, 6, -6, -6), 4, 4)
        size = theme.scale
        middle = self.width() / 2
        paint_eyes(painter, QRectF(middle - 32 * size, 16 * size, 64 * size, 25 * size), self.eye, theme)
        font = self.font()
        font.setPixelSize(round(18 * size))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(color)
        painter.drawText(
            QRectF(0, 48 * size, self.width(), 28 * size), Qt.AlignmentFlag.AlignCenter, EYE_LABEL[self.eye]
        )
        painter.end()


class RegisterDialog(Dialog):
    """editing 이 있으면 그 건의 내용을 고치는 창이 된다. 환자는 바꿀 수 없다."""

    def __init__(
        self,
        catalog: CatalogService,
        digits: int,
        theme: Theme,
        editing: Ticket | None = None,
        hint: PatientHint | None = None,
    ) -> None:
        title = "내용 고치기" if editing else "새 요청"
        super().__init__(title, "저장" if editing else "등록", theme, width=600)
        self._catalog = catalog
        self._digits = digits
        self._reasons_of = {
            match_key(exam.name): [r.name for r in catalog.items(CatalogKind.REASON, exam.id)]
            for exam in catalog.items(CatalogKind.EXAM)
        }
        self.body.setSpacing(18)
        self._hint = hint if editing is None and hint and self._fits(hint.patient_no) else None
        self._build_patient(editing)
        self._build_exam()
        self._build_change()
        self._build_reason()
        if editing:
            self._fill(editing)
            self.reason.setFocus()
        else:
            exams = self.exams.buttons()
            if len(exams) > 1:
                exams[0].setChecked(True)  # 가장 자주 바뀌는 검사
            self.number.setFocus()
        self._exam_changed()
        self._change_changed()

    # --- 만들기 --------------------------------------------------------------

    def _step(self, title: str) -> QVBoxLayout:
        step = QVBoxLayout()
        step.setSpacing(8)
        step.addWidget(label(title, "section"))
        self.body.addLayout(step)
        return step

    def _build_patient(self, editing: Ticket | None) -> None:
        step = self._step("1. 환자")
        self.number = QLineEdit()
        self.number.setObjectName("number")
        self.number.setPlaceholderText(f"등록번호 {self._digits}자리")
        self.number.textChanged.connect(self._number_changed)
        self.name = QLineEdit()
        self.name.setPlaceholderText("이름 (적지 않아도 됩니다)")
        line = QHBoxLayout()
        line.addWidget(self.number, 3)
        line.addWidget(self.name, 2)
        step.addLayout(line)
        # 앞 환자의 번호가 남아 있을 수 있어 저절로 채우지 않고 권하기만 한다
        self.suggestion = button("", self._use_hint, "choice")
        step.addWidget(self.suggestion, 0, Qt.AlignmentFlag.AlignLeft)
        if self._hint:
            name = texts.mask_name(self._hint.patient_name or "")
            parts = (self._hint.source, name, self._hint.patient_no, self._hint.exam_name)
            self.suggestion.setText(f"{' '.join(part for part in parts if part)} 넣기")
        self.suggestion.setVisible(self._hint is not None)
        self.name.setEnabled(editing is None)
        self.number.setEnabled(editing is None)

    def _build_exam(self) -> None:
        step = self._step("2. 검사")
        holder = QWidget()
        holder.setObjectName("scroll")
        flow = FlowLayout()
        holder.setLayout(flow)
        self.exams = QButtonGroup(self)
        for item in self._catalog.items(CatalogKind.EXAM):
            option = choice(item.name)
            self.exams.addButton(option)
            flow.addWidget(option)
        self.other_exam = choice("직접 입력")
        self.exams.addButton(self.other_exam)
        flow.addWidget(self.other_exam)
        self.exams.buttonClicked.connect(lambda: self._exam_changed())
        if flow.heightForWidth(round(540 * self.theme.scale)) > 150:
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFixedHeight(150)
            area.setWidget(holder)
            step.addWidget(area)
        else:
            step.addWidget(holder)
        self.exam_name = QLineEdit()
        self.exam_name.setPlaceholderText("검사 이름")
        step.addWidget(self.exam_name)

    def _build_change(self) -> None:
        step = self._step("3. 바꿀 눈")
        self.kinds = QButtonGroup(self)
        self.kind_row = QWidget()
        kinds = FlowLayout()
        self.kind_row.setLayout(kinds)
        for kind in ChangeKind:
            option = choice(CHANGE_KIND_LABEL[kind])
            option.setProperty("kind", str(kind))
            self.kinds.addButton(option)
            kinds.addWidget(option)
        self.kinds.buttons()[0].setChecked(True)
        self.kinds.buttonClicked.connect(lambda: self._change_changed())

        self.befores = QButtonGroup(self)
        self.before_row = QWidget()
        before = QHBoxLayout(self.before_row)
        before.setContentsMargins(0, 0, 0, 0)
        before.addWidget(label("지금 처방", "muted"))
        for eye in (Eye.OU, Eye.OD, Eye.OS):
            option = choice(EYE_LABEL[eye], "tab")
            option.setProperty("eye", str(eye))
            self.befores.addButton(option)
            before.addWidget(option)
        self.befores.buttons()[0].setChecked(True)
        self.befores.buttonClicked.connect(lambda: self._change_changed())
        before.addStretch(1)
        self.more = button("다른 종류의 변경", self._show_kinds, "quiet")
        before.addWidget(self.more)

        self.afters = QButtonGroup(self)
        self.eye_row = QWidget()
        eyes = QHBoxLayout(self.eye_row)
        eyes.setContentsMargins(0, 0, 0, 0)
        eyes.setSpacing(28)
        self.eye_buttons = {eye: EyeButton(eye, self.theme) for eye in (Eye.OD, Eye.OU, Eye.OS)}
        for eye_button in self.eye_buttons.values():
            self.afters.addButton(eye_button)
            eyes.addWidget(eye_button, 1)
        self.afters.buttonClicked.connect(lambda: self._change_changed())

        self.sentence = label("", "big", wrap=True)
        self.sentence.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sentence.setMinimumHeight(34)
        self.detail = QLineEdit()
        self.kind_row.hide()
        for widget in (self.kind_row, self.before_row, self.eye_row, self.sentence, self.detail):
            step.addWidget(widget)

    def _build_reason(self) -> None:
        step = self._step("4. 사유")
        self.reason_row = QFrame()
        self.reasons = FlowLayout()
        self.reason_row.setLayout(self.reasons)
        self.reason = QLineEdit()
        self.reason.setPlaceholderText("위에서 고르거나 직접 적어 주세요")
        step.addWidget(self.reason_row)
        step.addWidget(self.reason)

    def _fill(self, ticket: Ticket) -> None:
        change = ticket.change
        self.number.setText(ticket.patient_no)
        self.name.setText(texts.mask_name(ticket.patient_name))
        self._choose_exam(change.exam_name)
        for option in self.kinds.buttons():
            option.setChecked(option.property("kind") == change.kind)
        for option in self.befores.buttons():
            option.setChecked(option.property("eye") == (change.eye_before or Eye.OU))
        if change.eye_after:
            self.eye_buttons[change.eye_after].setChecked(True)
        self.detail.setText(change.detail)
        self.reason.setText(change.reason)
        if change.kind != ChangeKind.EYE:
            self._show_kinds()

    def _fits(self, number: str | None) -> bool:
        return re.fullmatch(rf"[0-9]{{{self._digits}}}", number or "") is not None

    # --- 고를 때마다 ---------------------------------------------------------

    def _number_changed(self, text: str) -> None:
        kept = digits_only(text)
        if kept != text:
            self.number.setText(kept)
            return
        self.problem.setText("")
        self.suggestion.setVisible(self._hint is not None and not kept)

    def _use_hint(self) -> None:
        if self._hint is None:
            return
        self.number.setText(self._hint.patient_no or "")
        if self._hint.patient_name:
            self.name.setText(self._hint.patient_name)
        if self._hint.exam_name:
            self._choose_exam(self._hint.exam_name)
            self._exam_changed()
        self.eye_buttons[Eye.OD].setFocus()

    def _choose_exam(self, name: str) -> None:
        listed = [b for b in self.exams.buttons() if match_key(b.text()) == match_key(name)]
        (listed[0] if listed else self.other_exam).setChecked(True)
        self.exam_name.setText(name)

    def _show_kinds(self) -> None:
        self.kind_row.show()
        self.more.hide()

    def _exam_changed(self) -> None:
        typing = self.other_exam.isChecked()
        self.exam_name.setVisible(typing)
        if typing and self.isVisible():
            self.exam_name.setFocus()
        clear_layout(self.reasons)
        for text in self._reasons_of.get(match_key(self.exam), []):
            self.reasons.addWidget(button(text, partial(self._pick_reason, text), "choice"))
        self.reason_row.setVisible(self.reasons.count() > 0)

    def _pick_reason(self, text: str) -> None:
        self.reason.setText(texts.toggle_part(self.reason.text(), text))
        self.reason.setFocus()

    def _change_changed(self) -> None:
        by_eye = self.kind == ChangeKind.EYE
        self.before_row.setVisible(by_eye)
        self.eye_row.setVisible(by_eye)
        self.sentence.setVisible(by_eye)
        self.detail.setVisible(not by_eye)
        self.detail.setPlaceholderText(
            {
                ChangeKind.EXAM: "어느 검사로 바꾸나요?",
                ChangeKind.REMOVE: "덧붙일 말 (적지 않아도 됩니다)",
            }.get(self.kind, "무엇을 바꾸나요?")
        )
        for eye, eye_button in self.eye_buttons.items():
            eye_button.setVisible(eye != self.eye_before)
            if eye == self.eye_before and eye_button.isChecked():
                self.afters.setExclusive(False)
                eye_button.setChecked(False)
                self.afters.setExclusive(True)
        after = self.eye_after
        self.problem.setText("")
        if after:
            self.sentence.setText(texts.eye_sentence(self.eye_before, after))
            self.sentence.setStyleSheet(f"color: {self.theme.eye[after]};")
        else:
            self.sentence.setText("촬영할 눈을 골라 주세요")
            self.sentence.setStyleSheet(f"color: {self.theme.muted}; font-size: {round(15 * self.theme.scale)}px;")

    # --- 값 ------------------------------------------------------------------

    @property
    def exam(self) -> str:
        checked = self.exams.checkedButton()
        if checked is None or checked is self.other_exam:
            return clean(self.exam_name.text())
        return checked.text()

    @property
    def kind(self) -> ChangeKind:
        return ChangeKind(picked(self.kinds).property("kind"))

    @property
    def eye_before(self) -> Eye:
        return Eye(picked(self.befores).property("eye"))

    @property
    def eye_after(self) -> Eye | None:
        checked = self.afters.checkedButton()
        return checked.eye if isinstance(checked, EyeButton) else None

    @property
    def change(self) -> RxChange:
        by_eye = self.kind == ChangeKind.EYE
        return RxChange(
            exam_name=self.exam,
            kind=self.kind,
            reason=self.reason.text(),
            eye_before=self.eye_before if by_eye else None,
            eye_after=self.eye_after if by_eye else None,
            detail="" if by_eye else self.detail.text(),
        )

    def missing(self) -> str:
        """빠진 칸 하나를 말하고, 커서를 그리로 옮긴다."""
        number = self.number.text()
        if not number and self._hint:
            self._use_hint()
            return "번호를 넣었습니다. 맞는지 확인해 주세요."
        if not self._fits(number):
            self.number.setFocus()
            count = f" 지금 {len(number)}자리입니다." if number else ""
            return f"등록번호는 숫자 {self._digits}자리입니다.{count}"
        if not self.exam:
            self.exam_name.setFocus()
            return "검사 이름을 적어 주세요."
        if self.kind == ChangeKind.EYE and self.eye_after is None:
            next(b for b in self.eye_buttons.values() if b.isVisible()).setFocus()
            return "촬영할 눈을 골라 주세요."
        if self.kind in (ChangeKind.EXAM, ChangeKind.OTHER) and not clean(self.detail.text()):
            self.detail.setFocus()
            return "무엇으로 바꾸는지 적어 주세요."
        if not clean(self.reason.text()):
            self.reason.setFocus()
            return "사유를 고르거나 적어 주세요."
        return ""
