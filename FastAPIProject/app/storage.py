"""JSON 文件存储：线程锁 + 原子写，无数据库。

设计要点：
- 每次读写都落盘，重启服务数据还在；
- 写入走「临时文件 + os.replace」，进程被 kill 也不会留下半截 JSON；
- 读文件失败 / 文件损坏时自动重建，避免一个坏文件把整个服务拖死；
- 进程内用 RLock 串行化写操作。多进程（多个 uvicorn worker）不保证，
  练习靶场单进程足够了。
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


class StorageError(RuntimeError):
    """数据文件读写失败。"""


def utc_now_iso() -> str:
    """带微秒的 UTC 时间戳，保证同一秒内的两次更新也能区分。"""
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def read_json_file(path: Path, factory: Callable[[], Any]) -> Any:
    """读 JSON；文件不存在、不是 JSON、结构不对时返回 factory() 的结果（不抛异常）。"""
    try:
        with path.open("r", encoding="utf-8") as fp:
            return json.load(fp)
    except (OSError, json.JSONDecodeError):
        return factory()


def atomic_write_json(path: Path, data: Any) -> None:
    """先写临时文件再 os.replace，读者永远看到完整 JSON。"""
    tmp_path: str | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.stem}-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(tmp_path, path)
        tmp_path = None
    except OSError as exc:
        raise StorageError(f"写入数据文件失败: {path}") from exc
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


class JsonItemStore:
    """条目集合的 JSON 文件存储，id 为自增整数。"""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        if not self.path.exists():
            atomic_write_json(self.path, {"next_id": 1, "items": []})

    # ------------------------------------------------------------------ 底层
    @staticmethod
    def _empty() -> dict[str, Any]:
        return {"next_id": 1, "items": []}

    def _read(self) -> dict[str, Any]:
        data = read_json_file(self.path, self._empty)
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            data = self._empty()
            atomic_write_json(self.path, data)
        data.setdefault("next_id", 1)
        return data

    def _write(self, data: dict[str, Any]) -> None:
        atomic_write_json(self.path, data)

    # ------------------------------------------------------------------ 查询
    def count(self) -> int:
        with self._lock:
            return len(self._read()["items"])

    def get(self, item_id: int) -> dict[str, Any] | None:
        with self._lock:
            for row in self._read()["items"]:
                if row.get("id") == item_id:
                    return dict(row)
        return None

    def list(
        self,
        *,
        keyword: str | None = None,
        category: str | None = None,
        page: int = 1,
        page_size: int = 10,
    ) -> tuple[int, list[dict[str, Any]]]:
        """返回 (命中总数, 当前页数据)。keyword 大小写不敏感地匹配 name/description。"""
        with self._lock:
            rows = [dict(r) for r in self._read()["items"]]

        if category:
            rows = [r for r in rows if r.get("category") == category]
        if keyword:
            kw = keyword.strip().lower()
            rows = [
                r
                for r in rows
                if kw in str(r.get("name", "")).lower() or kw in str(r.get("description", "")).lower()
            ]

        rows.sort(key=lambda r: r.get("id", 0), reverse=True)  # 新的在前
        total = len(rows)
        start = (page - 1) * page_size
        return total, rows[start : start + page_size]

    def summary(self) -> dict[str, Any]:
        """按分类汇总 + 库存货值，给「统计类断言」练习用。"""
        with self._lock:
            rows = [dict(r) for r in self._read()["items"]]

        by_category: dict[str, int] = {}
        total_stock = 0
        stock_value = 0.0
        for row in rows:
            category = str(row.get("category", "other"))
            by_category[category] = by_category.get(category, 0) + 1
            stock = int(row.get("stock", 0) or 0)
            total_stock += stock
            stock_value += stock * float(row.get("price", 0) or 0)

        return {
            "total": len(rows),
            "by_category": by_category,
            "total_stock": total_stock,
            "stock_value": round(stock_value, 2),
        }

    # ------------------------------------------------------------------ 写入
    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            item_id = int(data["next_id"])
            data["next_id"] = item_id + 1
            now = utc_now_iso()
            row = {**payload, "id": item_id, "created_at": now, "updated_at": now}
            data["items"].append(row)
            self._write(data)
            return dict(row)

    def create_many(self, payloads: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """批量创建：一次落盘，避免 N 次 IO；返回顺序与入参一致。"""
        if not payloads:
            return []
        with self._lock:
            data = self._read()
            created: list[dict[str, Any]] = []
            next_id = int(data["next_id"])
            now = utc_now_iso()
            for payload in payloads:
                row = {**payload, "id": next_id, "created_at": now, "updated_at": now}
                next_id += 1
                data["items"].append(row)
                created.append(dict(row))
            data["next_id"] = next_id
            self._write(data)
            return created

    def update(self, item_id: int, changes: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            data = self._read()
            for index, row in enumerate(data["items"]):
                if row.get("id") != item_id:
                    continue
                merged = {**row, **changes, "updated_at": utc_now_iso()}
                merged["id"] = item_id
                merged["created_at"] = row.get("created_at", merged["updated_at"])
                data["items"][index] = merged
                self._write(data)
                return dict(merged)
            return None

    def delete(self, item_id: int) -> bool:
        with self._lock:
            data = self._read()
            kept = [r for r in data["items"] if r.get("id") != item_id]
            if len(kept) == len(data["items"]):
                return False
            data["items"] = kept
            self._write(data)
            return True

    def clear(self) -> None:
        """清空所有数据并把 id 归零，压测 / 演示前重置用。"""
        with self._lock:
            self._write(self._empty())
