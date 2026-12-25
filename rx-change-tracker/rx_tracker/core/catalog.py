"""현장에서 고치는 목록: 검사, 검사별 자주 쓰는 사유, 직원 이름, 문구 카드.

검사, 사유, 직원은 지우지 않고 숨긴다. 예전 기록에 남은 이름이 무엇이었는지 알 수 있어야 한다.
문구 카드는 기록에 남지 않으므로 지운다.
티켓에는 이름이 글자로 저장되므로, 목록을 고쳐도 지난 기록은 바뀌지 않는다.
"""

import re
from dataclasses import replace

from .errors import CatalogConflict, InvalidInput, NotAllowed
from .events import CatalogChanged, EventBus
from .model import CatalogItem, CatalogKind
from .ports import Repository
from .roles import CAN_MANAGE_CATALOG, Station
from .text import clean, match_key

# 사유는 기획 단계의 추측이다. 현장에서 고치거나 숨긴다
INITIAL_EXAMS: dict[str, tuple[str, ...]] = {
    "SPECTRALIS OCT": ("매체 혼탁", "주시 불량", "협조 어려움", "환자 피로/통증"),
    "시야검사": ("단안 시력 저하", "환자 피로", "협조 불량", "시간 부족"),
}
INITIAL_PHRASES = ("처방변경", "우안", "좌안", "처방확인", "양안", "취소", "촬영", "부탁드립니다")


class CatalogService:
    def __init__(self, repository: Repository, bus: EventBus) -> None:
        self._repo = repository
        self._bus = bus

    def seed_if_empty(self) -> None:
        with self._repo.transaction():
            if self._repo.catalog():
                return
            for exam, reasons in INITIAL_EXAMS.items():
                exam_id = self._repo.add_catalog_item(CatalogKind.EXAM, exam, None).id
                for reason in reasons:
                    self._repo.add_catalog_item(CatalogKind.REASON, reason, exam_id)
            for phrase in INITIAL_PHRASES:
                self._repo.add_catalog_item(CatalogKind.PHRASE, phrase, None)

    def items(
        self, kind: CatalogKind, parent_id: int | None = None, include_hidden: bool = False
    ) -> list[CatalogItem]:
        return [
            item
            for item in self._repo.catalog()
            if item.kind == kind
            and item.parent_id == parent_id
            and (include_hidden or not item.hidden)
        ]

    def add(
        self, station: Station, kind: CatalogKind, name: str, parent_id: int | None = None
    ) -> CatalogItem:
        _check_role(station, kind)
        name = _checked_name(name, kind)
        with self._repo.transaction():
            if (kind == CatalogKind.REASON) != (parent_id is not None):
                raise InvalidInput("사유는 어느 검사의 사유인지 골라야 합니다.")
            if parent_id is not None and self._get(parent_id).kind != CatalogKind.EXAM:
                raise InvalidInput("사유는 검사 아래에만 넣을 수 있습니다.")
            self._check_unique(kind, parent_id, name)
            item = self._repo.add_catalog_item(kind, name, parent_id)
        self._bus.publish(CatalogChanged())
        return item

    def rename(self, station: Station, item_id: int, name: str) -> CatalogItem:
        with self._repo.transaction():
            item = self._get(item_id)
            _check_role(station, item.kind)
            name = _checked_name(name, item.kind)
            self._check_unique(item.kind, item.parent_id, name, except_id=item_id)
            item = replace(item, name=name)
            self._repo.update_catalog_item(item)
        self._bus.publish(CatalogChanged())
        return item

    def set_hidden(self, station: Station, item_id: int, hidden: bool) -> CatalogItem:
        with self._repo.transaction():
            item = replace(self._get(item_id), hidden=hidden)
            _check_role(station, item.kind)
            if item.kind == CatalogKind.PHRASE:
                raise InvalidInput("문구 카드는 숨기지 않고 지웁니다.")
            self._repo.update_catalog_item(item)
        self._bus.publish(CatalogChanged())
        return item

    def remove(self, station: Station, item_id: int) -> CatalogItem:
        with self._repo.transaction():
            item = self._get(item_id)
            if item.kind != CatalogKind.PHRASE:
                raise InvalidInput("검사, 사유, 직원은 지우지 않고 숨깁니다.")
            self._repo.delete_catalog_item(item_id)
        self._bus.publish(CatalogChanged())
        return item

    def reorder(self, station: Station, item_ids: list[int]) -> None:
        """같은 목록에 있는 것 전부(숨긴 것 포함)를 원하는 순서로 넘긴다."""
        if not item_ids:
            return
        with self._repo.transaction():
            first = self._get(item_ids[0])
            _check_role(station, first.kind)
            siblings = {
                item.id: item for item in self.items(first.kind, first.parent_id, include_hidden=True)
            }
            if sorted(item_ids) != sorted(siblings):
                raise CatalogConflict("다른 PC에서 목록이 바뀌었습니다. 새로 고친 뒤 다시 해 주세요.")
            for position, item_id in enumerate(item_ids):
                self._repo.update_catalog_item(replace(siblings[item_id], position=position))
        self._bus.publish(CatalogChanged())

    def _get(self, item_id: int) -> CatalogItem:
        for item in self._repo.catalog():
            if item.id == item_id:
                return item
        raise CatalogConflict("목록에서 찾을 수 없습니다. 새로 고친 뒤 다시 해 주세요.")

    def _check_unique(
        self, kind: CatalogKind, parent_id: int | None, name: str, except_id: int | None = None
    ) -> None:
        for item in self.items(kind, parent_id, include_hidden=True):
            if item.id != except_id and match_key(item.name) == match_key(name):
                where = "숨긴 목록에" if item.hidden else "목록에"
                raise CatalogConflict(f"'{item.name}'이(가) 이미 {where} 있습니다.")


def _check_role(station: Station, kind: CatalogKind) -> None:
    """문구 카드는 글을 쓰는 사람이 바로 고칠 수 있게 누구에게나 열어 둔다."""
    if kind != CatalogKind.PHRASE and station.role not in CAN_MANAGE_CATALOG:
        raise NotAllowed("목록은 검사실 접수대 PC에서만 고칠 수 있습니다.")


def _checked_name(name: str, kind: CatalogKind) -> str:
    name = clean(name)
    if not name:
        raise InvalidInput("이름을 적어 주세요.")
    if kind == CatalogKind.PHRASE and re.search(r"[0-9]{8}", name):
        # 카드는 모든 PC 에 계속 남으므로 환자 정보가 들어가면 안 된다
        raise InvalidInput("환자 등록번호가 든 문구는 카드로 저장할 수 없습니다.")
    return name
