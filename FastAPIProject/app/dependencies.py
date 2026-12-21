"""依赖注入：把 app.state 里的配置/存储取出来，并做 Bearer 鉴权。

抽成依赖的好处是测试里可以整体替换（app.dependency_overrides），
也可以在 create_app 时换掉 data_dir 实现数据隔离。
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings
from app.file_store import FileStore
from app.security import TokenError, decode_token
from app.storage import JsonItemStore
from app.token_store import TokenBlacklist
from app.user_store import UserStore

# auto_error=False：没带 token 时返回 None，由我们自己抛统一格式的 401
bearer_scheme = HTTPBearer(auto_error=False, description="登录接口拿到的 access_token")


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_store(request: Request) -> JsonItemStore:
    return request.app.state.store


def get_file_store(request: Request) -> FileStore:
    return request.app.state.file_store


def get_user_store(request: Request) -> UserStore:
    return request.app.state.user_store


def get_token_blacklist(request: Request) -> TokenBlacklist:
    return request.app.state.token_blacklist


def get_token_payload(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_app_settings),
    user_store: UserStore = Depends(get_user_store),
    blacklist: TokenBlacklist = Depends(get_token_blacklist),
) -> dict[str, Any]:
    """校验 Bearer token（签名 / 过期 / 未登出 / 用户仍存在），返回 payload。"""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少 Authorization: Bearer <token>",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_token(credentials.credentials, settings.secret_key)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    jti = payload.get("jti")
    if jti and blacklist.is_revoked(str(jti)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="token 已退出登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user_store.exists(str(payload["sub"])):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在或已注销",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def get_current_user(payload: dict[str, Any] = Depends(get_token_payload)) -> str:
    """从已校验的 payload 里取用户名。"""
    return str(payload["sub"])
