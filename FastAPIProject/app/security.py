"""极简 token 实现：HMAC-SHA256 签名的「伪 JWT」。

不引第三方库（python-jose / pyjwt 都没装），只用标准库，
结构是 base64url(payload) + "." + hexdigest，足以练「登录取 token → 带 token 调接口」
这条 JMeter 关联（correlation）链路。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any


class TokenError(ValueError):
    """token 无效、过期或被篡改。"""


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(text + padding)
    except (ValueError, TypeError) as exc:  # pragma: no cover - 只有畸形输入才会到这里
        raise TokenError("token 编码不合法") from exc


def _sign(body: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()


def create_access_token(subject: str, secret: str, expires_in_seconds: int = 3600) -> tuple[str, int]:
    """返回 (token, 有效期秒数)。expires_in_seconds 传负数可以造一个已过期的 token（测试用）。"""
    issued_at = int(time.time())
    payload = {
        "sub": subject,
        "iat": issued_at,
        "exp": issued_at + int(expires_in_seconds),
        "jti": _b64encode(hashlib.sha1(f"{subject}-{issued_at}-{time.time_ns()}".encode()).digest())[:12],
    }
    body = _b64encode(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    return f"{body}.{_sign(body, secret)}", int(expires_in_seconds)


def decode_token(token: str, secret: str) -> dict[str, Any]:
    """校验签名与过期时间，返回 payload。"""
    if not isinstance(token, str) or token.count(".") != 1:
        raise TokenError("token 格式不合法")
    body, signature = token.split(".", 1)
    if not hmac.compare_digest(_sign(body, secret), signature):
        raise TokenError("token 签名校验失败")
    try:
        payload = json.loads(_b64decode(body))
    except json.JSONDecodeError as exc:
        raise TokenError("token 内容不合法") from exc
    if not isinstance(payload, dict) or "sub" not in payload or "exp" not in payload:
        raise TokenError("token 内容不合法")
    if int(payload["exp"]) < int(time.time()):
        raise TokenError("token 已过期")
    return payload


PASSWORD_HASH_ALGORITHM = "pbkdf2_sha256"
PASSWORD_HASH_ITERATIONS = 100_000
_DUMMY_PASSWORD_HASH = (
    f"{PASSWORD_HASH_ALGORITHM}${PASSWORD_HASH_ITERATIONS}$"
    f"{'00' * 16}${'00' * 32}"
)


def hash_password(password: str) -> str:
    """用随机盐生成 PBKDF2-SHA256 哈希，明文密码不落盘。"""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_HASH_ITERATIONS
    )
    return f"{PASSWORD_HASH_ALGORITHM}${PASSWORD_HASH_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    """校验 PBKDF2 哈希；格式损坏时按校验失败处理。"""
    try:
        algorithm, iterations, salt, expected = password_hash.split("$")
        if algorithm != PASSWORD_HASH_ALGORITHM:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt),
            int(iterations),
        )
        expected_digest = bytes.fromhex(expected)
    except (AttributeError, TypeError, ValueError):
        return False
    return hmac.compare_digest(digest, expected_digest)


def dummy_verify(password: str) -> bool:
    """账号不存在时执行同等哈希计算，避免明显的时序差异。"""
    verify_password(password, _DUMMY_PASSWORD_HASH)
    return False


def verify_credentials(username: str, password: str, users: dict[str, str]) -> bool:
    """定长时间比较，避免通过响应时间猜密码。"""
    expected = users.get(username)
    if expected is None:
        # 账号不存在也给一次比较，避免明显的时序差异
        hmac.compare_digest(password, "dummy-password-for-timing")
        return False
    return hmac.compare_digest(password, expected)
