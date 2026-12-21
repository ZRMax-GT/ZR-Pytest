"""文件上传 / 列表 / 下载 / 删除。

上传用 multipart/form-data（字段名 file），写接口同样要 Bearer token；
GET 列表和下载公开，方便直接压下载链路。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Path, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.dependencies import get_current_user, get_file_store
from app.file_store import FileStore, FileTooLarge
from app.models import FileList, FileMeta

router = APIRouter(prefix="/files", tags=["files"])

FILE_ID_DESC = "文件 id（上传接口返回的 12 位十六进制串）"
TOKEN_REQUIRED = {"401": {"description": "未带 token 或 token 无效"}}


@router.post("", response_model=FileMeta, status_code=status.HTTP_201_CREATED,
             summary="上传文件（multipart/form-data，需要 token）",
             responses={**TOKEN_REQUIRED, "413": {"description": "文件超过大小上限"}})
async def upload_file(
    file: UploadFile = File(..., description="要上传的文件，字段名必须是 file"),
    file_store: FileStore = Depends(get_file_store),
    username: str = Depends(get_current_user),
) -> FileMeta:
    content = await file.read()
    try:
        row = file_store.save(
            filename=file.filename or "unnamed",
            content_type=file.content_type or "application/octet-stream",
            content=content,
        )
    except FileTooLarge as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc)) from exc
    return FileMeta(**row)


@router.get("", response_model=FileList, summary="已上传文件列表")
def list_files(file_store: FileStore = Depends(get_file_store)) -> FileList:
    rows = file_store.list()
    return FileList(total=len(rows), items=[FileMeta(**row) for row in rows])


@router.get("/{file_id}", response_model=FileMeta, summary="文件元信息")
def get_file_meta(
    file_id: str = Path(..., description=FILE_ID_DESC),
    file_store: FileStore = Depends(get_file_store),
) -> FileMeta:
    row = file_store.get(file_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"文件 {file_id} 不存在")
    return FileMeta(**row)


@router.get("/{file_id}/download", summary="下载文件（二进制流）")
def download_file(
    file_id: str = Path(..., description=FILE_ID_DESC),
    file_store: FileStore = Depends(get_file_store),
) -> FileResponse:
    row = file_store.get(file_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"文件 {file_id} 不存在")
    blob = file_store.blob_path(row)
    if not blob.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"文件 {file_id} 的实体已丢失")
    return FileResponse(path=blob, media_type=row["content_type"], filename=row["filename"])


@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT, summary="删除文件（需要 token）",
               responses=TOKEN_REQUIRED)
def delete_file(
    file_id: str = Path(..., description=FILE_ID_DESC),
    file_store: FileStore = Depends(get_file_store),
    username: str = Depends(get_current_user),
) -> Response:
    if not file_store.delete(file_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"文件 {file_id} 不存在")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
