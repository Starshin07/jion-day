"""색과 모양. 색은 상태와 눈에만 쓰고, 나머지는 어두운 검사실에서 눈부시지 않은 무채색으로 둔다."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

from ..core.fsm import Status
from ..core.model import AlertKind, Eye

FONT_DIR = Path(__file__).parent / "fonts"


@dataclass(frozen=True, slots=True)
class Theme:
    name: str
    page: str
    surface: str
    raised: str
    line: str
    text: str
    muted: str
    status: dict[Status, str]
    overdue: str
    on_overdue: str
    eye: dict[Eye, str]
    scale: float = 1.0  # 글자와 창의 크기
    full_number: bool = True  # False 면 등록번호 끝 네 자리만 보인다


DARK = Theme(
    name="dark",
    page="#15181b",
    surface="#1c2024",
    raised="#272d32",
    line="#343b42",
    text="#e4e8eb",
    muted="#9aa5ae",
    status={
        Status.REQUESTED: "#b4bec7",
        Status.NURSE_NOTIFIED: "#9aa9ff",
        Status.RX_CHANGED: "#62cf8c",
        Status.SENT: "#9aa5ae",
        Status.REJECTED: "#f2a24e",
        Status.CANCELED: "#9aa5ae",
    },
    overdue="#ff6f66",
    on_overdue="#2a0705",
    eye={Eye.OD: "#f4a9cb", Eye.OS: "#8ed4ee", Eye.OU: "#e4e8eb"},
)

LIGHT = Theme(
    name="light",
    page="#eef1f3",
    surface="#ffffff",
    raised="#e6eaed",
    line="#cfd6db",
    text="#1b2227",
    muted="#56626b",
    status={
        Status.REQUESTED: "#4d5963",
        Status.NURSE_NOTIFIED: "#3a4fc0",
        Status.RX_CHANGED: "#17733f",
        Status.SENT: "#56626b",
        Status.REJECTED: "#9a5200",
        Status.CANCELED: "#56626b",
    },
    overdue="#c2261c",
    on_overdue="#ffffff",
    eye={Eye.OD: "#a9246a", Eye.OS: "#0a6486", Eye.OU: "#1b2227"},
)

THEMES = {theme.name: theme for theme in (DARK, LIGHT)}


def alert_color(theme: Theme, kind: AlertKind) -> str:
    if kind == AlertKind.OVERDUE:
        return theme.overdue
    if kind == AlertKind.RX_CHANGED:
        return theme.status[Status.RX_CHANGED]
    if kind in (AlertKind.REJECTED, AlertKind.CANCELED, AlertKind.UNDONE, AlertKind.OWNER_ABSENT):
        return theme.status[Status.REJECTED]
    return theme.status[Status.NURSE_NOTIFIED]


def load_font() -> QFont:
    for path in sorted(FONT_DIR.glob("*.otf")):
        QFontDatabase.addApplicationFont(str(path))
    font = QFont(["Pretendard", "Malgun Gothic"])
    font.setPixelSize(14)
    font.setFeature(QFont.Tag("tnum"), 1)  # 초가 바뀌어도 숫자가 흔들리지 않게 폭을 맞춘다
    return font


def style_sheet(t: Theme, scale: float = 1.0) -> str:
    """scale 은 역할에 따라 더 크게 볼 때. 사람이 고른 글자 크기(t.scale)와 곱한다."""

    def px(size: float) -> str:
        return f"{round(size * scale * t.scale)}px"

    return f"""
    * {{ color: {t.text}; font-size: {px(14)}; }}
    QMainWindow, QDialog, #page {{ background: {t.page}; }}
    QScrollArea, #scroll, QStackedWidget {{ background: transparent; border: none; }}
    QToolTip {{ background: {t.raised}; color: {t.text}; border: 1px solid {t.line}; padding: 4px; }}

    #title {{ font-size: {px(16)}; font-weight: 700; }}
    #heading {{ font-size: {px(18)}; font-weight: 700; }}
    #section {{ font-size: {px(13)}; font-weight: 600; color: {t.muted}; }}
    #muted, #hint {{ color: {t.muted}; font-size: {px(13)}; }}
    #strong {{ font-size: {px(16)}; font-weight: 600; }}
    #timer {{ font-size: {px(22)}; font-weight: 600; }}
    #timer[late="true"] {{ color: {t.overdue}; }}
    #eye {{ font-size: {px(22)}; font-weight: 700; }}
    #big {{ font-size: {px(24)}; font-weight: 700; }}
    #note {{ color: {t.status[Status.REJECTED]}; font-size: {px(13)}; }}
    #problem {{ color: {t.overdue}; font-size: {px(13)}; }}
    #practice {{ background: {t.status[Status.REJECTED]}; color: {t.page}; font-weight: 700;
                 border-radius: 4px; padding: 3px 8px; font-size: {px(13)}; }}
    #trouble {{ background: {t.raised}; border-left: 6px solid {t.status[Status.REJECTED]};
                padding: {px(9)} {px(14)}; font-weight: 600; }}
    #late {{ background: {t.overdue}; color: {t.on_overdue}; font-size: {px(12)}; font-weight: 700;
             border-radius: 4px; padding: 2px 6px; }}

    #header {{ background: {t.surface}; border-bottom: 1px solid {t.line}; }}
    #row {{ background: {t.surface}; border: 1px solid {t.line}; border-radius: 6px; }}
    #panel {{ background: {t.surface}; border: 1px solid {t.line}; border-radius: 6px; }}
    #snack {{ background: {t.text}; border-radius: 6px; }}
    #snack QLabel {{ color: {t.page}; }}
    #snack QPushButton {{ color: {t.page}; background: transparent; border: 1px solid {t.muted}; }}

    QPushButton {{ background: {t.raised}; border: 1px solid {t.line}; border-radius: 5px;
                   padding: {px(6)} {px(12)}; font-weight: 600; }}
    QPushButton:hover {{ border-color: {t.muted}; }}
    QPushButton:pressed {{ background: {t.line}; }}
    QPushButton:focus {{ border-color: {t.text}; }}
    QPushButton:disabled {{ color: {t.muted}; background: transparent; }}
    QPushButton:checked {{ background: {t.text}; color: {t.page}; border-color: {t.text}; }}
    QPushButton#primary {{ background: {t.text}; color: {t.page}; border-color: {t.text}; }}
    QPushButton#primary:hover {{ background: {t.muted}; border-color: {t.muted}; }}
    QPushButton#primary:focus {{ border: 2px solid {t.status[Status.NURSE_NOTIFIED]}; }}
    QPushButton#primary:disabled {{ background: {t.raised}; color: {t.muted};
                                    border-color: {t.line}; }}
    QPushButton#quiet {{ background: transparent; border-color: transparent; color: {t.muted}; }}
    QPushButton#quiet:hover {{ color: {t.text}; border-color: {t.line}; }}
    QPushButton#quiet:focus {{ border-color: {t.text}; }}
    QPushButton#tab {{ background: transparent; border: none; border-radius: 5px; color: {t.muted};
                       padding: {px(6)} {px(10)}; }}
    QPushButton#tab:checked {{ background: {t.raised}; color: {t.text}; }}
    QPushButton#tab:focus {{ color: {t.text}; }}
    QPushButton#choice {{ padding: {px(8)} {px(14)}; }}
    QPushButton#card {{ padding: {px(12)} {px(16)}; font-size: {px(16)}; border-radius: 7px; }}
    QPushButton#card[removing="true"] {{ color: {t.overdue}; border-color: {t.overdue};
                                         background: transparent; }}
    QPushButton::menu-indicator {{ image: none; width: 0; }}

    QLineEdit, QComboBox {{ background: {t.surface}; border: 1px solid {t.line}; border-radius: 5px;
                 padding: {px(6)} {px(9)}; selection-background-color: {t.muted};
                 selection-color: {t.page}; }}
    QLineEdit:focus, QComboBox:focus {{ border-color: {t.text}; }}
    QLineEdit#phrase {{ font-size: {px(18)}; font-weight: 600; padding: {px(9)} {px(11)}; }}
    QLineEdit#number {{ font-size: {px(22)}; font-weight: 600; }}
    QComboBox::drop-down {{ border: none; width: {px(20)}; }}
    QComboBox QAbstractItemView {{ background: {t.surface}; border: 1px solid {t.line};
                                   selection-background-color: {t.raised};
                                   selection-color: {t.text}; }}
    QPlainTextEdit {{ background: {t.surface}; border: 1px solid {t.line}; border-radius: 6px;
                      padding: 4px; font-size: {px(12)}; color: {t.muted}; }}
    QListWidget {{ background: {t.surface}; border: 1px solid {t.line}; border-radius: 6px;
                   outline: none; padding: 4px; }}
    QListWidget::item {{ padding: {px(7)} {px(8)}; border-radius: 4px; }}
    QListWidget::item:selected {{ background: {t.raised}; color: {t.text}; }}
    QMenu {{ background: {t.surface}; border: 1px solid {t.line}; padding: 4px; }}
    QMenu::item {{ padding: {px(7)} {px(22)} {px(7)} {px(12)}; border-radius: 4px; }}
    QMenu::item:selected {{ background: {t.raised}; }}
    QMenu::item:disabled {{ color: {t.muted}; }}
    QMenu::separator {{ height: 1px; background: {t.line}; margin: 4px 6px; }}
    QCheckBox {{ spacing: {px(7)}; font-weight: 600; }}
    QCheckBox::indicator {{ width: {px(18)}; height: {px(18)}; border: 1px solid {t.muted};
                            border-radius: 4px; background: {t.page}; }}
    QCheckBox::indicator:checked {{ background: {t.status[Status.RX_CHANGED]};
                                    border-color: {t.status[Status.RX_CHANGED]}; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {t.line}; border-radius: 5px; min-height: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
        height: 0; background: none; }}
    """
