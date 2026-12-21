"""应用工厂：中间件 + 统一错误格式 + 路由装配。

用 create_app(settings) 而不是模块级单例，是为了让测试/压测时能给每个场景
一份独立的数据目录和独立的应用实例（互不污染）。
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import Settings, get_settings
from app.file_store import FileStore
from app.routers import auth, files, health, items
from app.storage import JsonItemStore
from app.token_store import TokenBlacklist
from app.user_store import UserStore

logger = logging.getLogger("app")


def _error_payload(request: Request, code: int, message: str, detail: Any = None) -> dict[str, Any]:
    """全站统一错误结构，测试断言直接盯 code / message。"""
    return {
        "code": code,
        "message": message,
        "detail": detail,
        "request_id": getattr(request.state, "request_id", None),
    }


def _validation_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    """只保留可 JSON 序列化的字段：Pydantic v2 的 ctx 里可能塞了异常对象。"""
    rows: list[dict[str, Any]] = []
    for err in exc.errors():
        rows.append(
            {
                "loc": list(err.get("loc", [])),
                "msg": str(err.get("msg", "")),
                "type": str(err.get("type", "")),
            }
        )
    return rows


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s [%(name)s] %(message)s",
    )

    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=(
            "用于练习 **Pytest 接口自动化** 与 **JMeter 性能测试** 的靶场：\n\n"
            "- 数据存放在 `data/` 下的 JSON 文件，无数据库，随时可清空重来\n"
            "- 写接口需要 Bearer token，天生带「登录取 token → 关联到后续请求」的链路\n"
            "- 统一错误结构 `{code, message, detail, request_id}`，每个响应都带 `X-Request-ID` 和耗时头"
        ),
        docs_url="/docs" if settings.enable_docs else None,
        redoc_url="/redoc" if settings.enable_docs else None,
        openapi_url="/openapi.json" if settings.enable_docs else None,
    )

    # 应用级单例：配置、存储、启动时间
    app.state.settings = settings
    app.state.store = JsonItemStore(settings.data_dir / settings.items_file)
    app.state.user_store = UserStore(settings.data_dir / "users.json")
    app.state.user_store.ensure_seed(settings.default_users)
    app.state.token_blacklist = TokenBlacklist(settings.data_dir / "revoked_tokens.json")
    app.state.file_store = FileStore(
        index_path=settings.data_dir / settings.files_index_file,
        blob_dir=settings.data_dir / settings.upload_dir_name,
        max_bytes=settings.max_upload_bytes,
    )
    app.state.start_time = time.time()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        # Chrome 私有网络访问（PNA）：网页版调试工具（豆包/Apifox 等）从公网页面
        # 直连 127.0.0.1 时，预检会要求这个开关，否则浏览器报 "CORS request rejected"。
        allow_private_network=settings.allow_private_network,
        expose_headers=["X-Request-ID", "X-Process-Time-Ms"],
        max_age=600,
    )

    @app.middleware("http")
    async def trace_middleware(request: Request, call_next):
        """给每个请求打 request_id 并计时：日志排查 + 压测结果对账都用得上。"""
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        cost_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = f"{cost_ms:.2f}"
        logger.info(
            "%s %s -> %s %.2fms rid=%s",
            request.method,
            request.url.path,
            response.status_code,
            cost_ms,
            request_id,
        )
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(request, exc.status_code, str(exc.detail)),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_error_payload(request, 422, "请求参数校验失败", _validation_errors(exc)),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("未处理异常 rid=%s", getattr(request.state, "request_id", None))
        return JSONResponse(
            status_code=500,
            content=_error_payload(request, 500, "服务内部错误"),
        )

    prefix = settings.api_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(items.router, prefix=prefix)
    app.include_router(files.router, prefix=prefix)

    @app.get("/", tags=["root"], summary="根路径：确认服务已启动")
    def root() -> dict[str, str]:
        return {
            "message": "Hello World",
            "docs": "/docs",
            "health": f"{prefix}/health",
        }

    @app.get("/hello/{name}", tags=["root"], summary="打招呼（保留原始模板接口）")
    def say_hello(name: str) -> dict[str, str]:
        return {"message": f"Hello {name}"}

    return app
