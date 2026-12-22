# conftest.py

import pytest,allure,json,ast,mimetypes
from common.data_snapshot import DataSnapshot
from common.data_helper import ReadFileData
from pathlib import Path
from common.case_runner import FILES_DIR



rdata = ReadFileData()
ini = rdata.load_ini(Path(__file__).parent.parent.parent / "config" / "setting.ini")["host"]
BACKUP_JSON_LIST = ast.literal_eval(ini["backup_manager_json_list"])
BACKUP_DIRS_LIST = ast.literal_eval(ini["backup_manager_dirs_list"])

# @pytest.fixture(scope="session")
# def data_backup():
#
#     backup_manager = DataSnapshot(
#
#         file_paths=BACKUP_JSON_LIST,
#         dirs=BACKUP_DIRS_LIST
#     )
#     backup_manager.snapshot()
#     yield
#     backup_manager.restore()











# 实体存储目录，与 data_backup 里 dirs 保持一致
FASTAPI_ROOT = Path(__file__).resolve().parent.parent.parent.parent / "FastAPIProject"
FILES_STORE_DIR = FASTAPI_ROOT / "data" / "files"
DOWNLOAD_SAMPLE = "use_datar.csv"          # 复用 add_file 已有的样本，不新增资产


def _upload_with_bytes(client, filename: str, content: bytes) -> dict:
    """直接以字节上传，避免依赖 data/files 下是否真存在该样本"""
    resp = client.request(
        path="/api/files",
        method="POST",
        files={"file": (filename, content,
                        mimetypes.guess_type(filename)[0] or "application/octet-stream")},
        auth=True,
    )
    assert resp.status_code == 201, f"前置上传失败: {resp.status_code} {resp.text[:200]}"
    return resp.json()


def _locate_blob(file_id: str) -> Path:
    candidates = sorted(str(p) for p in FILES_STORE_DIR.parent.rglob("*") if p.is_file())
    print(f"\n[diag] FILES_STORE_DIR = {FILES_STORE_DIR}")
    print(f"[diag] 上级目录全部文件: {candidates[:20]}")
    """定位实体文件：先按 id 直取，再退化为模糊匹配（兼容带后缀/分目录的存储实现）"""
    direct = FILES_STORE_DIR / file_id
    if direct.is_file():
        return direct
    matches = [p for p in FILES_STORE_DIR.rglob(f"*{file_id}*") if p.is_file()]
    assert len(matches) == 1, f"定位实体失败: {FILES_STORE_DIR} 下匹配 {file_id} → {matches}"
    return matches[0]


@pytest.fixture(scope="session")
def download_ctx(data_backup, auth_client):
    """
    download_file 的前置数据工厂，产出 run_case 的 context：
      ok_file_id   : 一次成功上传的文件 id（实体完好）
      ok_sha256    : 该次上传 D1 返回的 sha256，作为下载体的比对基准
      lost_file_id : 元信息存在、实体已被删掉的 id
    依赖 data_backup → 快照先于脏数据产生，session 结束时统一 restore，不残留。
    """
    sample = FILES_DIR / DOWNLOAD_SAMPLE
    ok = _upload_with_bytes(auth_client, DOWNLOAD_SAMPLE, sample.read_bytes())

    # 内容故意与上面的样本不同，避免服务端按内容去重导致两个 id 相同
    lost = _upload_with_bytes(auth_client, "entity_lost_probe.txt", b"entity-lost-probe\n")
    _locate_blob(lost["id"]).unlink()          # 模拟运维误删实体

    allure.attach(
        json.dumps({"ok": ok, "lost": lost}, ensure_ascii=False, indent=2),
        name="download 前置数据",
        attachment_type=allure.attachment_type.JSON,
    )
    return {
        "ok_file_id": ok["id"],
        "ok_sha256": ok["sha256"],
        "ok_content_type": ok["content_type"],
        "lost_file_id": lost["id"],
    }
