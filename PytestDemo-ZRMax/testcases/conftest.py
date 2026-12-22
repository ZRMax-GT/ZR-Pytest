import pytest
import ast
import allure
import json


from core.rest_client import ApiClient
from common.data_helper import ReadFileData
from common.data_snapshot import DataSnapshot
from pathlib import Path
from datetime import datetime






rdata = ReadFileData()
FASTAPI_ROOT = Path(__file__).resolve().parent.parent.parent / "FastAPIProject"
ini = rdata.load_ini(Path(__file__).parent.parent / "config" / "setting.ini")["host"]
# BACKUP_JSON_LIST = ast.literal_eval(ini["backup_manager_json_list"])
# BACKUP_DIRS_LIST = ast.literal_eval(ini["backup_manager_dirs_list"])

def _rebase(p: str) -> str:
    path = Path(p)
    # Windows 盘符路径（D:/...）在 Linux 上 is_absolute() 为 False，
    # 所以不能只看 is_absolute，要看路径里是否包含 FastAPIProject 锚点
    if "FastAPIProject" in path.parts:
        idx = path.parts.index("FastAPIProject")
        return str(FASTAPI_ROOT.joinpath(*path.parts[idx + 1:]))
    return str(path)



BACKUP_JSON_LIST = [_rebase(p) for p in ast.literal_eval(ini["backup_manager_json_list"])]
BACKUP_DIRS_LIST = [_rebase(d) for d in ast.literal_eval(ini["backup_manager_dirs_list"])]

@pytest.fixture(scope="session")
def auth_client(client):
    resp = client.post("/api/auth/login", json={"username" :"admin", "password" : "admin123"})
    allure.attach(
        json.dumps(resp.json(), ensure_ascii=False, indent=2),
        name="登录响应", attachment_type=allure.attachment_type.JSON
    )

    # client.token = resp.json()["access_token"]        # client 已自动保存 token

    yield client
    # 抹除 token
    client.post("/api/auth/logout", auth=True)
    client.clear_token()


@pytest.fixture(scope="session")
def client():
    _Client = ApiClient(api_root_url="http://127.0.0.1:8000", timeout=10)
    yield _Client
    _Client.post("/api/auth/logout", auth=True)



# @pytest.fixture(scope="session")
# def client():
#     c = ApiClient(api_root_url="http://127.0.0.1:8000", timeout=5)
#     yield c
#     c.session.close()

# @pytest.fixture(scope="session")
# def auth_client(client):
#     """client 基础上登录 admin，获得 token"""
#     resp = client.post("/api/auth/login",
#                        json={"username": "admin", "password": "admin123"})
#     assert resp.status_code == 200, f"login failed: {resp.text}"
#     yield client
#     client.post("/api/auth/logout", auth=True)
#     client.clear_token()



@pytest.fixture(scope="session")
def data_backup():

    backup_manager = DataSnapshot(

        file_paths=BACKUP_JSON_LIST,
        dirs=BACKUP_DIRS_LIST
    )
    backup_manager.snapshot()
    yield
    backup_manager.restore()




FILES_DIR = Path(__file__).resolve().parent.parent / "data" / "files"
@pytest.fixture
def create_file(request):
    """在 data/files 下创建临时文件，测试结束后清理 fixture 产生的文件, yield出去的类型为 Path"""
    # 允许通过 parametrize 传入文件名，默认 create_in_fixture.txt
    file_name = getattr(request, "param", "create_in_fixture.txt")

    # 1. 确保目录存在
    if FILES_DIR:
        FILES_DIR.mkdir(parents=True, exist_ok=True)

    # 2. 创建文件
    file_path = FILES_DIR / file_name
    file_path.write_text("fixture created content", encoding="utf-8")

    yield file_path  # 把文件路径暴露给测试用例，方便断言/上传

    # 3. 销毁：只删 fixture 创建的文件，避免误删其他文件
    file_path.unlink(missing_ok=True)
    # 如果希望连目录一起清（仅当目录是空的时候才删得掉，较安全）
    if FILES_DIR:
        try:
            FILES_DIR.rmdir()  # 目录非空会抛异常，说明还有别的文件，不删
        except OSError:
            pass


@pytest.fixture
def userdata():
    """提供测试账号数据. 缺键时在 setup 阶段立即报错, 而不是传 None 进请求."""
    ts = datetime.now().strftime("%m%d%H%M%S%f")
    user = {
        "uname":       f"{ini['uname']}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
        "email":       f"{ini['email']}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
        "password":    ini["password"],
        "newpassword": ini["newpassword"],
    }
    return user





DATA_DIR = Path(__file__).resolve().parent.parent / "data"
@pytest.fixture
def item_dict():
    """读取 item_list.yaml, 返回条目数据与动态计算的 summary 期望值.

    返回结构:
        {
            "items": [...],              # 原始条目列表
            "total": int,                # 条目总数
            "by_category": {...},        # 各类别数量
            "total_stock": int,          # 总库存
            "stock_value": int,          # 总货值 (price * stock 之和)
        }
    """
    items = rdata.load_yaml(DATA_DIR / "item_list.yaml")["items"]

    by_category = {}
    for item in items:
        by_category[item["category"]] = by_category.get(item["category"], 0) + 1

    _dict = {
        "items": items,
        "total": len(items),
        "by_category": by_category,
        "total_stock": sum(i["stock"] for i in items),
        "stock_value": sum(i["price"] * i["stock"] for i in items),
    }
    return _dict


# if __name__ == '__main__':
#     # from core.rest_client import ApiClient
#     # from types import SimpleNamespace
#
#     client = ApiClient(api_root_url="http://127.0.0.1:8000", timeout=5)
#     api = AuthAPI(client)
#
#     # B1 注册（匿名，可能 201 也可能 400 用户已存在，都算跑通）
#     r = api.register("smoke_user", "P@ss1234")
#     print("register:", r.status_code, r.json())
#
#     # B2 登录 → 基座自动 set_token
#     r = api.login("admin", "admin123")
#     print("login:", r.status_code, "token 已提取:", bool(client.token))
#     assert r.status_code == 200, r.text
#
#     # B3 me（auth: true → 应自动带 token）
#     r = api.me()
#     print("me:", r.status_code, r.json())
#
#     # B6 登出 + 清 token
#     print("logout:", api.logout().status_code)
#     client.clear_token()
#     client.session.close()

