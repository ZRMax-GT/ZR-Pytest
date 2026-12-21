"""
业务流测试专用 conftest。

分层原则：
- session 级基础设施（client / auth_client / data_backup）复用上层 conftest，不重写；
- 本文件只提供 function 级"状态工厂"：每个业务流测试拿到独立、唯一、可自清理的状态。
- 业务流用户绝不复用 admin（auth_client），改密/注销只作用于自己注册的用户。
"""
import time
import json
import pytest
import allure

from core.rest_client import ApiClient
from common.assertions import ExpectEngine


# ============================================================
# 1. 唯一性保障：所有业务流数据的命名来源
# ============================================================

@pytest.fixture()
def unique_username():
    """时间戳用户名，天然不冲突，运行可重复，无需清理逻辑"""
    return f"flow_user_{int(time.time() * 1000)}"


@pytest.fixture()
def unique_item_name():
    return f"flow_item_{int(time.time() * 1000)}"


# ============================================================
# 2. 裸请求助手：绕过 auth_client 的自动鉴权
#    业务流测的是登录态本身，token 必须由流程自己拿、自己传
# ============================================================

def bare_request(client: ApiClient, method: str, path: str, token: str = "", **kwargs):
    """业务流专用请求：不使用 client.token，鉴权完全由调用方显式传入"""
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return client.request(path=path, method=method, headers=headers, **kwargs)


# ============================================================
# 3. 用户状态工厂（链式：唯一名 → 已注册 → 已登录 → 带 token 的客户端上下文）
# ============================================================

@pytest.fixture()
def registered_user(client, unique_username):
    """已注册用户。前置断言快速失败；提供 change_password 便于改密类流程"""
    pwd = "oldpass123"
    resp = bare_request(client, "POST", "/api/auth/register",
                        json={"username": unique_username, "password": pwd})
    assert resp.status_code == 201, f"前置失败：注册 {unique_username} 未成功: {resp.text}"
    return {"username": unique_username, "password": pwd}


@pytest.fixture()
def user_token(client, registered_user):
    """登录态 token。挂 allure 便于排查"""
    resp = bare_request(client, "POST", "/api/auth/login",
                        json={"username": registered_user["username"],
                              "password": registered_user["password"]})
    assert resp.status_code == 200, f"前置失败：登录未成功: {resp.text}"
    token = resp.json()["access_token"]
    allure.attach(token, name="flow_user token", attachment_type=allure.attachment_type.TEXT)
    return token


@pytest.fixture()
def flow_user(client, registered_user, user_token):
    """用户完整上下文：一个对象带齐流程所需的所有状态"""
    return {
        "username": registered_user["username"],
        "password": registered_user["password"],
        "token": user_token,
        # 帮手方法：流程内发带自身 token 的请求
        "req": lambda method, path, **kw: bare_request(
            client, method, path, token=user_token, **kw),
    }


# ============================================================
# 4. 条目状态工厂：依赖 flow_user，产出 item_id 及可清理句柄
# ============================================================

@pytest.fixture()
def created_item(flow_user, unique_item_name):
    """已创建的条目。teardown 尽力删除——流程中途失败也不留脏数据"""
    payload = {"name": unique_item_name, "category": "test", "price": 1.0, "stock": 1}
    resp = flow_user["req"]("POST", "/api/items", json=payload)
    assert resp.status_code == 201, f"前置失败：创建条目未成功: {resp.text}"
    body = resp.json()

    yield {"payload": payload, **body}  # 含 id / created_at 等，供跨步骤对比

    # teardown：尽力清理，失败不抛错（session 级 data_backup 是最终兜底）
    try:
        flow_user["req"]("DELETE", f"/api/items/{body['id']}")
    except Exception:
        pass


# ============================================================
# 5. 流程级快照：业务流模块跑完由 data_backup 统一还原
#    （上层 session 级 data_backup 已覆盖；这里只是显式声明依赖，
#     保证含业务流的 session 一定有快照兜底）
# ============================================================

@pytest.fixture()
def flow_backup(data_backup):
    """业务流测试显式依赖数据快照。function 级：每个流测试都确认快照存在"""
    yield data_backup


# ========== 断言辅助（可被同目录所有测试文件使用） ==========


@pytest.fixture
def check():
    def _check(resp, *, status=None, fields=None, message=None, elapsed_lt=None):
        expected = {}
        if status is not None:
            expected["status_code"] = status
        if fields:
            expected["json_fields"] = fields
        if message is not None:
            expected["message"] = message
        if elapsed_lt:
            expected["elapsed_lt"] = elapsed_lt
        ExpectEngine(resp).run(expected).execute()

    return _check


import ast, logging
from pathlib import Path
from common.data_helper import ReadFileData

ITEMS_JSON_PATH = "items.json"  # 按你的实际路径修改

host = ReadFileData().load_ini(Path(__file__).resolve().parent.parent.parent / "config" / "setting.ini")["host"]
path = ast.literal_eval(host["backup_manager_json_list"])[1]

logger = logging.getLogger(__name__)

@pytest.fixture()
def clear_items(file_path: str = path) -> dict:
    """清空 items.json 中的所有 items，并把 next_id 重置为 1。

    前置条件：已自行备份原数据。
    返回清空后的数据结构，方便确认。
    """
    # 1. 读取原文件（顺便校验文件存在且格式合法）
    with open(file_path, encoding="utf-8") as f:
        data = json.load(f)

    old_count = len(data.get("items", []))
    old_next_id = data.get("next_id")

    # 2. 清空 items，重置 next_id
    data["items"] = []
    data["next_id"] = 1

    # 3. 写回文件
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    logger.info(f"清空完成：原有 {old_count} 条记录（next_id={old_next_id}），现 items 为空，next_id 重置为 1")

    return data


if __name__ == "__main__":
    result = ""
    print(path)
