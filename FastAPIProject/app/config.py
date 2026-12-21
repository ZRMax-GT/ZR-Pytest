"""运行配置。

所有可调项都能用环境变量覆盖，这样本地、CI、JMeter 压测环境可以共用一份代码。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = BASE_DIR / "data"


def _env_str(name: str, default: str) -> str:
    value = os.getenv(name)
    return default if value is None or not value.strip() else value.strip()


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on", "y"}


@dataclass
class Settings:
    """应用配置。测试里直接 Settings(data_dir=tmp_path) 就能拿到一份隔离配置。"""

    app_name: str = "FastAPI 练习项目"
    version: str = "1.0.0"
    api_prefix: str = "/api"
    data_dir: Path = DEFAULT_DATA_DIR
    items_file: str = "items.json"
    files_index_file: str = "files.json"
    upload_dir_name: str = "files"
    max_upload_bytes: int = 5 * 1024 * 1024
    page_size_default: int = 10
    page_size_max: int = 100
    secret_key: str = "dev-secret-key-change-me"
    token_expire_minutes: int = 60
    enable_docs: bool = True
    # 允许「公网网页」直连本机（Chrome 私有网络访问 PNA）。
    # 豆包/Apifox 这类网页版接口调试工具调用 http://127.0.0.1 时，预检会带
    # Access-Control-Request-Private-Network: true，不放行就会被浏览器拦成 CORS 错误。
    allow_private_network: bool = True
    # 练习用账号：生产里当然要换成真正的用户体系
    default_users: dict[str, str] = field(
        default_factory=lambda: {
            "admin": "admin123",
            "demo": "demo123",
        }
    )

    def __post_init__(self) -> None:
        # 允许 Settings(data_dir="某个目录") 这种字符串写法，统一转成 Path
        self.data_dir = Path(self.data_dir)


def get_settings() -> Settings:
    """从环境变量构造配置；create_app 每调用一次就取一份新的。"""
    return Settings(
        app_name=_env_str("APP_NAME", "FastAPI 练习项目"),
        version=_env_str("APP_VERSION", "1.0.0"),
        api_prefix=_env_str("APP_API_PREFIX", "/api"),
        data_dir=Path(_env_str("APP_DATA_DIR", str(DEFAULT_DATA_DIR))),
        items_file=_env_str("APP_ITEMS_FILE", "items.json"),
        files_index_file=_env_str("APP_FILES_INDEX_FILE", "files.json"),
        upload_dir_name=_env_str("APP_UPLOAD_DIR", "files"),
        max_upload_bytes=_env_int("APP_MAX_UPLOAD_BYTES", 5 * 1024 * 1024),
        page_size_default=_env_int("APP_PAGE_SIZE_DEFAULT", 10),
        page_size_max=_env_int("APP_PAGE_SIZE_MAX", 100),
        secret_key=_env_str("APP_SECRET_KEY", "dev-secret-key-change-me"),
        token_expire_minutes=_env_int("APP_TOKEN_EXPIRE_MINUTES", 60),
        enable_docs=_env_bool("APP_ENABLE_DOCS", True),
        allow_private_network=_env_bool("APP_ALLOW_PRIVATE_NETWORK", True),
        default_users={
            "admin": _env_str("APP_ADMIN_PASSWORD", "admin123"),
            "demo": _env_str("APP_DEMO_PASSWORD", "demo123"),
        },
    )
