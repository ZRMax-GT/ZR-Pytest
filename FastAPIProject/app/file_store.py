"""上传文件的存储：二进制落 data/files/ 目录，元信息落 data/files.json。

靶场里之所以要这个接口：multipart/form-data 是接口测试和压测里最常见、
也最容易踩坑的一类请求（文件句柄、Content-Type、大小限制、下载校验）。
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.storage import atomic_write_json, read_json_file, utc_now_iso

SAFE_NAME_RE = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff._-]+")
MAX_NAME_LEN = 80


class FileTooLarge(ValueError):
    """超过大小上限。"""


def _safe_filename(filename: str) -> str:
    """去掉路径分隔符和怪字符，防目录穿越；保留扩展名。"""
    name = Path(filename or "unnamed").name
    stem, suffix = os.path.splitext(name)
    stem = SAFE_NAME_RE.sub("_", stem)[:MAX_NAME_LEN] or "file"
    suffix = SAFE_NAME_RE.sub("", suffix)[:16]
    return f"{stem}{suffix}"


def _atomic_write_bytes(path: Path, content: bytes) -> None:
    tmp_path: str | None = None
    try:
        fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), prefix=".upload-", suffix=".tmp")
        with os.fdopen(fd, "wb") as fp:
            fp.write(content)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(tmp_path, path)
        tmp_path = None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


class FileStore:
    def __init__(self, index_path: str | Path, blob_dir: str | Path, max_bytes: int = 5 * 1024 * 1024) -> None:
        self.index_path = Path(index_path)
        self.blob_dir = Path(blob_dir)
        self.max_bytes = max_bytes
        self._lock = threading.RLock()
        self.blob_dir.mkdir(parents=True, exist_ok=True)
        if not self.index_path.exists():
            self._write({"files": []})

    # ------------------------------------------------------------------ 底层
    @staticmethod
    def _empty() -> dict[str, Any]:
        return {"files": []}

    def _read(self) -> dict[str, Any]:
        data = read_json_file(self.index_path, self._empty)
        if not isinstance(data, dict) or not isinstance(data.get("files"), list):
            data = self._empty()
            self._write(data)
        return data

    def _write(self, data: dict[str, Any]) -> None:
        atomic_write_json(self.index_path, data)

    # ------------------------------------------------------------------ 接口
    def count(self) -> int:
        with self._lock:
            return len(self._read()["files"])

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self._read()["files"]]

    def get(self, file_id: str) -> dict[str, Any] | None:
        with self._lock:
            for row in self._read()["files"]:
                if row.get("id") == file_id:
                    return dict(row)
        return None

    def blob_path(self, row: dict[str, Any]) -> Path:
        return self.blob_dir / str(row["stored_name"])

    def save(self, *, filename: str, content_type: str, content: bytes) -> dict[str, Any]:
        if len(content) > self.max_bytes:
            raise FileTooLarge(f"文件超过大小上限 {self.max_bytes} 字节")
        with self._lock:
            data = self._read()
            file_id = uuid.uuid4().hex[:12]
            safe_name = _safe_filename(filename)
            stored_name = f"{file_id}_{safe_name}"
            _atomic_write_bytes(self.blob_dir / stored_name, content)
            row = {
                "id": file_id,
                "filename": safe_name,
                "stored_name": stored_name,
                "size": len(content),
                "content_type": content_type or "application/octet-stream",
                "sha256": hashlib.sha256(content).hexdigest(),
                "uploaded_at": utc_now_iso(),
            }
            data["files"].append(row)
            self._write(data)
            return dict(row)

    def delete(self, file_id: str) -> bool:
        with self._lock:
            data = self._read()
            kept, removed = [], None
            for row in data["files"]:
                if row.get("id") == file_id and removed is None:
                    removed = row
                    continue
                kept.append(row)
            if removed is None:
                return False
            data["files"] = kept
            self._write(data)
            blob = self.blob_dir / str(removed["stored_name"])
            if blob.exists():
                blob.unlink(missing_ok=True)
            return True

    def clear(self) -> None:
        with self._lock:
            self._write(self._empty())
            for blob in self.blob_dir.glob("*"):
                if blob.is_file():
                    blob.unlink(missing_ok=True)
