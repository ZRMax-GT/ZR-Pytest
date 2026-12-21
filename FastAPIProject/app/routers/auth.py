"""注册、登录、改密、注销：练习完整的用户与 token 关联链路。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.config import Settings
from app.dependencies import (
    get_app_settings,
    get_current_user,
    get_token_blacklist,
    get_token_payload,
    get_user_store,
)
from app.models import (
    ChangePasswordRequest,
    CurrentUser,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    TokenResponse,
)
from app.security import create_access_token
from app.token_store import TokenBlacklist
from app.user_store import UserExistsError, UserStore

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=CurrentUser,
    status_code=status.HTTP_201_CREATED,
    summary="注册新用户",
    responses={409: {"description": "用户名已被占用"}},
)
def register(
    payload: RegisterRequest,
    user_store: UserStore = Depends(get_user_store),
) -> CurrentUser:
    try:
        row = user_store.create(payload.username, payload.password)
    except UserExistsError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return CurrentUser(username=row["username"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="用用户名密码换 access_token",
    responses={401: {"description": "用户名或密码错误"}},
)
def login(
    payload: LoginRequest,
    settings: Settings = Depends(get_app_settings),
    user_store: UserStore = Depends(get_user_store),
) -> TokenResponse:
    if not user_store.verify(payload.username, payload.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    token, expires_in = create_access_token(
        subject=payload.username,
        secret=settings.secret_key,
        expires_in_seconds=settings.token_expire_minutes * 60,
    )
    return TokenResponse(access_token=token, expires_in=expires_in, username=payload.username)


@router.get("/me", response_model=CurrentUser, summary="用 token 换当前用户名")
def read_me(username: str = Depends(get_current_user)) -> CurrentUser:
    return CurrentUser(username=username)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="退出登录（吊销当前 token）",
    responses={401: {"description": "未登录、token 无效或已退出登录"}},
)
def logout(
    payload: dict = Depends(get_token_payload),
    blacklist: TokenBlacklist = Depends(get_token_blacklist),
) -> Response:
    """只吊销当前这一个 token，账号和其他设备的 token 不受影响。"""
    jti = payload.get("jti")
    if jti:
        blacklist.revoke(str(jti), int(payload["exp"]))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/change-password",
    response_model=MessageResponse,
    summary="通过旧密码修改密码（需要 token）",
    responses={400: {"description": "旧密码错误"}, 401: {"description": "未登录或用户已注销"}},
)
def change_password(
    payload: ChangePasswordRequest,
    username: str = Depends(get_current_user),
    user_store: UserStore = Depends(get_user_store),
) -> MessageResponse:
    if not user_store.verify(username, payload.old_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="旧密码错误")
    if not user_store.change_password(username, payload.new_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在或已注销")
    return MessageResponse(message="密码修改成功")


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="永久注销当前账号（需要 token）",
    responses={401: {"description": "未登录或用户已注销"}},
)
def delete_me(
    username: str = Depends(get_current_user),
    user_store: UserStore = Depends(get_user_store),
) -> Response:
    if not user_store.delete(username):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在或已注销")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
