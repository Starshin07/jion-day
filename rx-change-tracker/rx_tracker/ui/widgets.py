"""여러 화면에서 함께 쓰는 작은 부품."""

from collections.abc import Callable

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QKeyEvent, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QComboBox,
    QLabel,
    QLayout,
    QLayoutItem,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from ..core.fsm import STATUS_LABEL, Status
from ..core.model import Eye
from .theme import DARK, Theme


def label(text: str, name: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


def button(text: str, on_click: Callable[[], object], name: str = "") -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.setAutoDefault(False)
    widget.clicked.connect(lambda: on_click())
    return widget


def choice(text: str, name: str = "choice") -> QPushButton:
    """여럿 중 하나를 고르는 단추."""
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.setCheckable(True)
    widget.setAutoDefault(False)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def picked(group: QButtonGroup) -> QAbstractButton:
    """처음부터 하나가 골라져 있는 묶음에서 지금 고른 것."""
    checked = group.checkedButton()
    assert checked is not None
    return checked


def paint_eyes(painter: QPainter, area: QRectF, eye: Eye | None, theme: Theme) -> None:
    """환자를 마주 본 모습. 왼쪽이 우안(OD), 오른쪽이 좌안(OS). 촬영할 눈만 칠한다."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gap = area.width() * 0.12
    width = (area.width() - gap) / 2
    for index, side in enumerate((Eye.OD, Eye.OS)):
        box = QRectF(area.x() + index * (width + gap), area.y(), width, area.height())
        box.adjust(1, 1, -1, -1)
        on = eye in (side, Eye.OU)
        color = QColor(theme.eye[side] if on else theme.muted)
        painter.setPen(QPen(color, 1.5))
        painter.setBrush(color if on else Qt.BrushStyle.NoBrush)
        painter.drawEllipse(box)
        if on:
            radius = min(box.width(), box.height()) * 0.24
            painter.setBrush(QColor(theme.page))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(box.center()), radius, radius)


class EyeGlyph(QWidget):
    def __init__(self, eye: Eye | None, theme: Theme, width: int = 46) -> None:
        super().__init__()
        self._eye = eye
        self._theme = theme
        self.setFixedSize(width, round(width * 0.4))

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        paint_eyes(painter, QRectF(self.rect()), self._eye, self._theme)
        painter.end()


def app_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(DARK.surface))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(0, 0, 64, 64, 12, 12)
    paint_eyes(painter, QRectF(6, 21, 52, 22), Eye.OD, DARK)
    painter.end()
    return QIcon(pixmap)


def status_pill(status: Status, theme: Theme) -> QLabel:
    color = QColor(theme.status[status])
    red, green, blue = color.red(), color.green(), color.blue()
    pill = label(STATUS_LABEL[status])
    pill.setStyleSheet(
        f"color: {theme.status[status]}; background: rgba({red}, {green}, {blue}, 38); "
        "font-weight: 700; border-radius: 4px; padding: 2px 7px;"
    )
    pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return pill


class Combo(QComboBox):
    """모양을 바꾸면 사라지는 화살표를 직접 그린다."""

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.palette().windowText().color(), 1.6))
        x, y = self.width() - 15.0, self.height() / 2 - 2
        painter.drawPolyline([QPointF(x - 4, y), QPointF(x, y + 4), QPointF(x + 4, y)])
        painter.end()


class EnterLineEdit(QLineEdit):
    """Enter 를 스스로 처리하는 칸. 창의 '저장'까지 함께 눌리지 않는다."""

    def keyPressEvent(self, event: QKeyEvent) -> None:
        super().keyPressEvent(event)
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()


class FlowLayout(QLayout):
    """단추를 왼쪽부터 채우고, 자리가 모자라면 다음 줄로 넘긴다."""

    def __init__(self, spacing: int = 8) -> None:
        super().__init__()
        self._items: list[QLayoutItem] = []
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._arrange(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._arrange(rect, move=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _arrange(self, rect: QRect, move: bool) -> int:
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            size = item.sizeHint()
            if x > rect.x() and x + size.width() > rect.right() + 1:
                x, y, line = rect.x(), y + line + self.spacing(), 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), size))
            x += size.width() + self.spacing()
            line = max(line, size.height())
        return y + line - rect.y()


def discard(widget: QWidget) -> None:
    """치우기 전에 커서를 거둔다. 그냥 숨기면 커서가 옆 단추로 옮겨 가 엉뚱한 것이 눌릴 수 있다."""
    focused = widget.window().focusWidget()
    if focused is not None and (focused is widget or widget.isAncestorOf(focused)):
        focused.clearFocus()
    widget.hide()
    widget.deleteLater()


def clear_layout(layout: QLayout) -> None:
    while (item := layout.takeAt(0)) is not None:
        widget = item.widget()
        if widget is not None:
            discard(widget)
