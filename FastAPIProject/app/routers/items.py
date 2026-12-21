"""条目 CRUD。

约定（也是给压测脚本定好的契约）：
- 查询类接口（GET）公开，方便不带 token 做纯 GET 压测；
- 写接口（POST / PUT / PATCH / DELETE）必须带 Bearer token；
- 列表接口统一返回 {total, page, page_size, pages, items}，支持分页 + keyword/category 过滤。
"""

from __future__ import annotations

import math
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status

from app.config import Settings
from app.dependencies import get_app_settings, get_current_user, get_store
from app.models import (
    CATEGORIES,
    Category,
    Item,
    ItemBatchCreate,
    ItemCreate,
    ItemList,
    ItemSummary,
    ItemUpdate,
)
from app.storage import JsonItemStore

router = APIRouter(prefix="/items", tags=["items"])

ITEM_ID_DESC = "条目 id（自增整数，从 1 开始）"
TOKEN_REQUIRED = {"401": {"description": "未带 token 或 token 无效"}}


@router.post("", response_model=Item, status_code=status.HTTP_201_CREATED, summary="创建条目（需要 token）",
             responses=TOKEN_REQUIRED)
def create_item(
    payload: ItemCreate,
    store: JsonItemStore = Depends(get_store),
    username: str = Depends(get_current_user),
) -> Item:
    row = store.create(payload.model_dump())
    return Item(**row)


@router.post("/batch", response_model=list[Item], status_code=status.HTTP_201_CREATED,
             summary="批量创建条目（需要 token，一次 1~50 条）", responses=TOKEN_REQUIRED)
def create_items_bulk(
    payload: ItemBatchCreate,
    store: JsonItemStore = Depends(get_store),
    username: str = Depends(get_current_user),
) -> list[Item]:
    rows = store.create_many([item.model_dump() for item in payload.items])
    return [Item(**row) for row in rows]


@router.get("", response_model=ItemList, summary="条目列表（分页 + 过滤）")
def list_items(
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    page_size: int | None = Query(None, ge=1, le=200, description="每页条数，默认取配置值，最大 100"),
    keyword: str | None = Query(None, max_length=50, description="按名称/描述模糊搜索，大小写不敏感"),
    category: Category | None = Query(None, description="按分类过滤"),
    settings: Settings = Depends(get_app_settings),
    store: JsonItemStore = Depends(get_store),
) -> ItemList:
    size = min(page_size or settings.page_size_default, settings.page_size_max)
    total, rows = store.list(keyword=keyword, category=category, page=page, page_size=size)
    return ItemList(
        total=total,
        page=page,
        page_size=size,
        pages=math.ceil(total / size) if total else 0,
        items=[Item(**row) for row in rows],
    )


# 注意：/meta/* 是两段以上的固定路径，故意和 /{item_id} 分开命名空间，
# 否则 GET /items/stats 会先命中 /{item_id} 而被当成非法 id 返回 422。
@router.get("/meta/categories", summary="可用的分类枚举")
def list_categories() -> dict[str, list[str]]:
    return {"categories": list(CATEGORIES)}


@router.get("/meta/summary", response_model=ItemSummary, summary="条目统计（按分类汇总 / 库存货值）")
def item_summary(store: JsonItemStore = Depends(get_store)) -> ItemSummary:
    return ItemSummary(**store.summary())


@router.get("/{item_id}", response_model=Item, summary="按 id 查条目")
def get_item(
    item_id: int = Path(..., ge=1, description=ITEM_ID_DESC),
    store: JsonItemStore = Depends(get_store),
) -> Item:
    row = store.get(item_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"条目 {item_id} 不存在")
    return Item(**row)


@router.put("/{item_id}", response_model=Item, summary="全量更新（需要 token）", responses=TOKEN_REQUIRED)
def replace_item(
    payload: ItemCreate,
    item_id: int = Path(..., ge=1, description=ITEM_ID_DESC),
    store: JsonItemStore = Depends(get_store),
    username: str = Depends(get_current_user),
) -> Item:
    row = store.update(item_id, payload.model_dump())
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"条目 {item_id} 不存在")
    return Item(**row)


@router.patch("/{item_id}", response_model=Item, summary="局部更新（需要 token）", responses=TOKEN_REQUIRED)
def patch_item(
    payload: ItemUpdate,
    item_id: int = Path(..., ge=1, description=ITEM_ID_DESC),
    store: JsonItemStore = Depends(get_store),
    username: str = Depends(get_current_user),
) -> Item:
    changes: dict[str, Any] = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请求体里没有可更新的字段")
    row = store.update(item_id, changes)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"条目 {item_id} 不存在")
    return Item(**row)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT, summary="删除条目（需要 token）",
               responses=TOKEN_REQUIRED)
def delete_item(
    item_id: int = Path(..., ge=1, description=ITEM_ID_DESC),
    store: JsonItemStore = Depends(get_store),
    username: str = Depends(get_current_user),
) -> Response:
    if not store.delete(item_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"条目 {item_id} 不存在")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
