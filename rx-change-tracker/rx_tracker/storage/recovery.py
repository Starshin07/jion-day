"""저장 파일이 망가졌으면 가장 최근의 멀쩡한 백업으로 되살린다. 망가진 파일도 버리지 않고 옆에 둔다."""

import shutil
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..core.errors import StorageError
from .sqlite_repository import BACKUP_PATTERN


@dataclass(frozen=True, slots=True)
class Recovery:
    """화면은 켜질 때 이 내용을 알린다. restored_from 이 None 이면 쓸 수 있는 백업이 없어 새로 시작했다."""

    damaged_file: Path
    restored_from: Path | None


def recover_if_damaged(path: Path, backup_dir: Path, now: datetime) -> Recovery | None:
    if not path.exists() or _is_healthy(path):
        return None
    damaged = path.with_name(f"{path.name}.damaged-{now:%Y%m%d-%H%M%S}")
    try:
        path.rename(damaged)
        for suffix in ("-wal", "-shm"):
            side = path.with_name(path.name + suffix)
            if side.exists():
                side.rename(damaged.with_name(damaged.name + suffix))
        for backup in sorted(backup_dir.glob(BACKUP_PATTERN), reverse=True):
            if _is_healthy(backup):
                shutil.copyfile(backup, path)
                return Recovery(damaged, backup)
    except OSError as error:
        raise StorageError(f"망가진 저장 파일을 복구하지 못했습니다: {error}") from error
    return Recovery(damaged, None)


def _is_healthy(path: Path) -> bool:
    try:
        db = sqlite3.connect(path, timeout=5)
        try:
            # 크기가 0으로 잘린 파일은 검사를 통과하지만 표가 하나도 없다
            has_tables = db.execute("PRAGMA user_version").fetchone()[0] > 0
            return bool(has_tables and db.execute("PRAGMA quick_check").fetchone()[0] == "ok")
        finally:
            db.close()
    except sqlite3.OperationalError as error:
        # 다른 프로그램이 잡고 있거나 권한이 없는 것은 망가진 것이 아니다. 파일을 치우면 안 된다
        raise StorageError(f"저장 파일을 열 수 없습니다: {error}") from error
    except sqlite3.DatabaseError:
        return False
