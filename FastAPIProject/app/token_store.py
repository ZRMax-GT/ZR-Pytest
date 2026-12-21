"""登出用的 token 黑名单：data/revoked_tokens.json。

token 是无状态的，所以「登出」只能把它的 `jti` 记进黑名单；
校验时先查黑名单，再查签名与过期时间。过期条目会顺手清理，文件不会无限变大。
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from app.storage import atomic_write_json, read_json_file


class TokenBlacklist:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        if not self.path.exists():
            self._write({"tokens": []})

    # ------------------------------------------------------------------ 底层
    @staticmethod
    def _empty() -> dict[str, Any]:
        return {"tokens": []}

    def _read(self) -> dict[str, Any]:
        data = read_json_file(self.path, self._empty)
        if not isinstance(data, dict) or not isinstance(data.get("tokens"), list):
            data = self._empty()
            self._write(data)
        return data

    def _write(self, data: dict[str, Any]) -> None:
        atomic_write_json(self.path, data)

    # ------------------------------------------------------------------ 接口
    def revoke(self, jti: str, expires_at: int) -> None:
        """把某个 token 拉黑，直到它自己过期。重复撤销幂等。"""
        with self._lock:
            data = self._prune(self._read())
            if any(row.get("jti") == jti for row in data["tokens"]):
                self._write(data)
                return
            data["tokens"].append(
                {"jti": jti, "expires_at": int(expires_at), "revoked_at": int(time.time())}
            )
            self._write(data)

    def is_revoked(self, jti: str) -> bool:
        with self._lock:
            data = self._prune(self._read())
            return any(row.get("jti") == jti for row in data["tokens"])

    def count(self) -> int:
        with self._lock:
            return len(self._prune(self._read())["tokens"])

    def clear(self) -> None:
        with self._lock:
            self._write(self._empty())

    def _prune(self, data: dict[str, Any]) -> dict[str, Any]:
        """丢掉已经自然过期的记录（这些 token 本来也校验不过了）。"""
        now = int(time.time())
        data["tokens"] = [row for row in data["tokens"] if int(row.get("expires_at", 0)) > now]
        return data
