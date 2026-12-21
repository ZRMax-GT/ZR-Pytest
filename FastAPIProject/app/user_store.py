"""用户表：data/users.json。只存口令哈希，不存明文。

结构：
    {"users": [{"username": "...", "password_hash": "pbkdf2_sha256$...",
                "created_at": "...", "updated_at": "..."}]}
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from app.security import dummy_verify, hash_password, verify_password
from app.storage import atomic_write_json, read_json_file, utc_now_iso


class UserExistsError(ValueError):
    """用户名已被占用。"""


class UserStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        if not self.path.exists():
            self._write({"users": []})

    # ------------------------------------------------------------------ 底层
    @staticmethod
    def _empty() -> dict[str, Any]:
        return {"users": []}

    def _read(self) -> dict[str, Any]:
        data = read_json_file(self.path, self._empty)
        if not isinstance(data, dict) or not isinstance(data.get("users"), list):
            data = self._empty()
            self._write(data)
        return data

    def _write(self, data: dict[str, Any]) -> None:
        atomic_write_json(self.path, data)

    # ------------------------------------------------------------------ 查询
    def count(self) -> int:
        with self._lock:
            return len(self._read()["users"])

    def names(self) -> list[str]:
        with self._lock:
            return sorted(str(row["username"]) for row in self._read()["users"])

    def get(self, username: str) -> dict[str, Any] | None:
        with self._lock:
            for row in self._read()["users"]:
                if row.get("username") == username:
                    return dict(row)
        return None

    def exists(self, username: str) -> bool:
        return self.get(username) is not None

    def verify(self, username: str, password: str) -> bool:
        """账号不存在也走一次等耗时的哈希校验，防止用户名枚举。"""
        row = self.get(username)
        if row is None:
            dummy_verify(password)
            return False
        return verify_password(password, str(row.get("password_hash", "")))

    # ------------------------------------------------------------------ 写入
    def create(self, username: str, password: str) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            if any(row.get("username") == username for row in data["users"]):
                raise UserExistsError(f"用户名 {username} 已被占用")
            now = utc_now_iso()
            row = {
                "username": username,
                "password_hash": hash_password(password),
                "created_at": now,
                "updated_at": now,
            }
            data["users"].append(row)
            self._write(data)
            return dict(row)

    def change_password(self, username: str, new_password: str) -> bool:
        with self._lock:
            data = self._read()
            for index, row in enumerate(data["users"]):
                if row.get("username") != username:
                    continue
                data["users"][index] = {
                    **row,
                    "password_hash": hash_password(new_password),
                    "updated_at": utc_now_iso(),
                }
                self._write(data)
                return True
            return False

    def delete(self, username: str) -> bool:
        with self._lock:
            data = self._read()
            kept = [row for row in data["users"] if row.get("username") != username]
            if len(kept) == len(data["users"]):
                return False
            data["users"] = kept
            self._write(data)
            return True

    def ensure_seed(self, users: dict[str, str]) -> list[str]:
        """首次启动（用户表为空）时，用配置里的练习账号初始化一次。

        之后不再覆盖：改了 APP_ADMIN_PASSWORD 也不会悄悄重置已存在账号的口令。
        """
        with self._lock:
            data = self._read()
            if data["users"]:
                return []
            now = utc_now_iso()
            created: list[str] = []
            for username, password in users.items():
                data["users"].append(
                    {
                        "username": username,
                        "password_hash": hash_password(password),
                        "created_at": now,
                        "updated_at": now,
                    }
                )
                created.append(username)
            self._write(data)
            return created

    def clear(self) -> None:
        with self._lock:
            self._write(self._empty())
