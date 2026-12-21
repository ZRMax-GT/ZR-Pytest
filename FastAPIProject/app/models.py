"""Pydantic 模型：既是请求校验，也是 OpenAPI 文档和测试断言的依据。

练习点：Field 约束、Literal 枚举、field_validator、PATCH 用的全可选模型。
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Category = Literal["book", "food", "tool", "other", "electronics"]
CATEGORIES: tuple[str, ...] = ("book", "food", "tool", "other", "electronics")

PRICE_MAX = 100000.0


class ItemBase(BaseModel):
    name: str = Field(min_length=1, max_length=50, description="条目名称，去掉首尾空格后不能为空")
    description: str = Field(default="", max_length=200, description="描述，最长 200 字")
    price: float = Field(ge=0, le=PRICE_MAX, description="单价，0 ~ 100000")
    category: Category = Field(default="other", description="分类")
    stock: int = Field(default=0, ge=0, le=10000, description="库存")

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name 不能是空白字符串")
        return value


class ItemCreate(ItemBase):
    """POST /items 的请求体。"""


class ItemBatchCreate(BaseModel):
    """POST /items/batch 的请求体：一次最多 50 条，任一条不合法则整体 422。"""

    items: list[ItemCreate] = Field(min_length=1, max_length=50)


class ItemUpdate(BaseModel):
    """PATCH /items/{id} 的请求体：字段全可选，未传的字段保持原值。"""

    name: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=200)
    price: float | None = Field(default=None, ge=0, le=PRICE_MAX)
    category: Category | None = None
    stock: int | None = Field(default=None, ge=0, le=10000)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("name 不能是空白字符串")
        return value


class Item(ItemBase):
    """响应体：在创建字段基础上补上服务端生成的 id 与时间戳。"""

    id: int
    created_at: datetime
    updated_at: datetime


class ItemList(BaseModel):
    total: int = Field(description="命中总数（过滤后的）")
    page: int
    page_size: int
    pages: int = Field(description="总页数，total=0 时为 0")
    items: list[Item]


class ItemSummary(BaseModel):
    total: int
    by_category: dict[str, int]
    total_stock: int
    stock_value: float = Field(description="库存货值合计 = Σ(price * stock)，保留两位小数")


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=64)


class RegisterRequest(LoginRequest):
    """POST /auth/register 的请求体，约束与登录保持一致。"""


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=1, max_length=64)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="有效期，单位秒")
    username: str


class CurrentUser(BaseModel):
    username: str


class MessageResponse(BaseModel):
    message: str


class HealthResponse(BaseModel):
    status: Literal["ok"]
    app: str
    version: str
    time: datetime
    uptime_seconds: float
    data_file: str
    items_count: int
    files_count: int


class FileMeta(BaseModel):
    id: str
    filename: str
    size: int
    content_type: str
    sha256: str
    uploaded_at: datetime


class FileList(BaseModel):
    total: int
    items: list[FileMeta]
