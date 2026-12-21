import allure
import pytest

from common.case_runner import run_case


@pytest.mark.usefixtures("data_backup")
class TestEntryLifecycle(object):


    @pytest.mark.usefixtures("data_backup")
    @allure.title("注册 → 登录 → 创建条目 → 查详情 → PATCH → PUT → DELETE → 注销 → 再次登录")
    def test_full_crud_flow(self, client, userdata):
        """TC-E2E-001"""
        uname = userdata.get("uname")
        password = userdata.get("password")


        # ---------- 1. 注册 ----------
        api_data = {"method": "POST", "path": "/api/auth/register"}
        request = {"json": {"username": uname, "password": password}}
        expected = {
            "status_code": 201,
            "json_fields": {"username": uname},
            "elapsed_lt": 2,
        }
        case_data = {
            "case_id": "E2E测试 -- 注册",
            "title": "E2E测试 :: CRUD",
            "severity": "critical",
            "request": request,
            "expected": expected,
        }

        run_case(client, api_data, case_data)

        # ---------- 2. 登录 ----------
        api_data = {"method": "POST", "path": "/api/auth/login"}
        request = {"json": {"username": uname, "password": password}}
        expected = {
            "status_code": 200,
            "json_fields": {
                "token_type": "bearer",
                "expires_in": "> 0",
                "access_token": "not_null",
            },
            "elapsed_lt": 2,
        }
        case_data = {
            "case_id": "E2E测试 -- 登录",
            "title": "E2E测试",
            "severity": "critical",
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

        # ---------- 3. 创建条目 ----------
        api_data = {"method": "POST", "path": "/api/items"}
        item_name = "iphone18"
        request = {
            "json": {
                "name": item_name,
                "price": 8999,
                "category": "tool",
                "stock": 100,
            }
        }
        expected = {
            "status_code": 201,
            "json_fields": {"name": item_name, "price": 8999, "stock": 100},
        }
        case_data = {
            "case_id": "E2E测试 -- 创建条目",
            "title": "E2E测试",
            "severity": "critical",
            "auth": True,
            "request": request,
            "expected": expected,
        }
        create_item_res = run_case(client, api_data, case_data)

        # ---------- 4. 查详情 ----------
        _id = create_item_res.json().get("id")
        assert _id, "创建条目未返回 id, 后续步骤无法执行"

        api_data = {"method": "GET", "path": f"/api/items/{_id}"}
        request = {}
        expected = {
            "status_code": [200, 201],
            "json_fields": {"id": _id, "name": [item_name]},
        }
        case_data = {
            "case_id": "E2E测试 -- 查详情",
            "title": "E2E测试",
            "severity": "critical",
            "auth": False,
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

        # ---------- 5. PATCH 局部修改 ----------
        api_data = {"method": "PATCH", "path": f"/api/items/{_id}"}
        request = {"json": {"price": 6999, "category": "tool", "stock": 300}}
        expected = {
            "status_code": 200,
            "json_fields": {"price": 6999, "category": "tool", "stock": 300},
        }
        case_data = {
            "case_id": "E2E测试 -- 局部修改",
            "title": "E2E测试",
            "severity": "critical",
            "auth": True,
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

        # ---------- 6. PUT 全量修改 ----------
        api_data = {"method": "PUT", "path": f"/api/items/{_id}"}
        request = {
            "json": {
                "name": item_name + " pro max",
                "price": 13899,
                "category": "tool",
                "stock": 1220,
            }
        }
        expected = {
            "status_code": 200,
            "json_fields": {
                "name": item_name + " pro max",
                "price": 13899,
                "category": "tool",
                "stock": 1220,
            },
        }
        case_data = {
            "case_id": "E2E测试 -- 修改",
            "title": "E2E测试",
            "severity": "critical",
            "auth": True,
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

        # ---------- 7. DELETE ----------
        api_data = {"method": "DELETE", "path": f"/api/items/{_id}"}
        request = {}
        expected = {"status_code": 204, "json_fields": {}}
        case_data = {
            "case_id": "E2E测试 -- 删除",
            "title": "E2E测试",
            "severity": "critical",
            "auth": True,
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

        # ---------- 8. 注销 ----------
        api_data = {"method": "POST", "path": "/api/auth/logout"}
        request = {}
        expected = {"status_code": 204, "json_fields": {}}
        case_data = {
            "case_id": "E2E测试 -- 登出",
            "title": "E2E测试",
            "severity": "critical",
            "auth": True,
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

        # ---------- 9. 再次登录 ----------
        api_data = {"method": "POST", "path": "/api/auth/login"}
        request = {"json": {"username": uname, "password": password}}
        expected = {
            "status_code": 200,
            "json_fields": {
                "token_type": "bearer",
                "expires_in": "> 0",
                "access_token": "not_null",
            },
            "elapsed_lt": 2,
        }
        case_data = {
            "case_id": "E2E测试 -- 登录",
            "title": "E2E测试 :: CRUD",
            "severity": "critical",
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

    @pytest.mark.usefixtures("data_backup")
    @allure.title("summary 接口的数据一致性")
    def test_summary_consistency(self, auth_client, item_dict, clear_items):
        """TC-E2E-002: 批量创建后, summary 接口的统计必须与实际数据一致.
        期望值全部由 item_dict fixture 基于 item_list.yaml 动态计算."""
        # ---------- 1. 批量创建 ----------
        api_data = {"method": "POST", "path": "/api/items/batch"}
        request = {"json": {"items": item_dict["items"]}}
        expected = {
            "status_code": 201,
            "json_type": {"$": "list"},
            "elapsed_lt": 2,
        }
        case_data = {
            "case_id": "E2E测试 -- 批量创建",
            "title": "E2E测试 :: summary 接口的数据一致性",
            "severity": "critical",
            "auth": True,
            "request": request,
            "expected": expected,
        }
        run_case(auth_client, api_data, case_data)

        # ---------- 2. 查 summary, 与动态计算的期望值比对 ----------
        api_data = {"method": "GET", "path": "/api/items/meta/summary"}
        request = {}
        expected = {
            "status_code": 200,
            "json_fields": {
                "total": item_dict["total"],
                "by_category": item_dict["by_category"],
                "total_stock": item_dict["total_stock"],
                "stock_value": item_dict["stock_value"],
            },
            "elapsed_lt": 2,
        }
        case_data = {
            "case_id": "E2E测试 -- 查 summary",
            "title": "E2E测试 :: summary 接口的数据一致性",
            "severity": "critical",
            "auth": False,
            "request": request,
            "expected": expected,
        }
        run_case(auth_client, api_data, case_data)

        # ---------- 3. 清理由 data_backup 快照恢复, 无需手动删除 ----------

    @pytest.mark.usefixtures("data_backup")
    @allure.title("上传下载内容一致 (sha256 比对)")
    def test_upload_download_sha256(self, auth_client, create_file):
        # ---------- 1. 获取现存文件列表 ----------
        run_case(
            auth_client,
            {"method": "GET", "path": "/api/files"},
            {
                "case_id": "E2E测试 :: 文件list",
                "title": "E2E测试 :: 上传下载内容一致",
                "severity": "critical",
                "request": {},
                "expected": {
                    "status_code": 200,
                    "json_type": {"total": "int", "items": "list"},
                },
            },
        )

        # ---------- 2. 上传文件 ----------
        filename = create_file.name
        result_2 = run_case(
            auth_client,
            {"method": "POST", "path": "/api/files"},
            {
                "case_id": "E2E测试 :: 上传文件",
                "request": {"upload_file": filename, "file_field": "file"},
                "auth": True,
                "expected": {
                    "status_code": 201,
                    "json_type": {"id": "str", "filename": "str",
                                  "size": "int", "sha256": "str"},
                    "json_fields": {"size": "> 0", "filename": filename},
                },
            },
        )
        _id = result_2.json().get("id")
        assert _id, "上传文件未返回 id, 后续步骤无法执行"

        # ---------- 3. 获取元信息（context 渲染路径参数） ----------
        run_case(
            auth_client,
            {"method": "GET", "path": "/api/files/{file_id}"},
            {
                "case_id": "E2E测试 :: 获取元信息",
                "request": {},
                "path_params": {"file_id": "{file_id}"},
                "expected": {
                    "status_code": 200,
                    "json_fields": {"id": "{file_id}", "filename": filename},
                    "json_type": {"id": "str", "filename": "str"},
                },
            },
            context={"file_id": _id},
        )

        # ---------- 4. 下载并断言 sha256 ----------
        run_case(
            auth_client,
            {"method": "GET", "path": "/api/files/{file_id}/download"},
            {
                "case_id": "E2E测试 :: 下载比对 sha256",
                "request": {},
                "auth": True,
                "path_params": {"file_id": "{file_id}"},
                "expected": {
                    "status_code": 200,
                    "sha256": "{upload_sha256}",
                },
            },
            context={
                "file_id": _id,
                "upload_sha256": result_2.json().get("sha256"),
            },
        )

        # ---------- 5. 删除上传的文件 ----------
        run_case(
            auth_client,
            {"method": "DELETE", "path": "/api/files/{file_id}"},
            {
                "case_id": "E2E测试 :: 删除文件",
                "request": {},
                "auth": True,
                "path_params": {"file_id": "{file_id}"},
                "expected": {"status_code": 204, "json_fields": {}},
            },
            context={"file_id": _id},
        )

    @pytest.mark.usefixtures("data_backup")
    @allure.title("改密后旧密码失效, 新密码生效, 旧 token 仍有效")
    def test_change_password_keeps_old_token(self, client, userdata):
        """TC-E2E-003: 验证密码修改后的凭据生命周期"""
        uname = userdata.get("uname")
        password = userdata.get("password")
        newpassword = userdata.get("newpassword")

        # ---------- 1. 注册 ----------
        api_data = {"method": "POST", "path": "/api/auth/register"}
        request = {"json": {"username": uname, "password": password}}
        expected = {
            "status_code": 201,
            "json_fields": {"username": uname},
            "elapsed_lt": 1,
        }
        case_data = {
            "case_id": "E2E测试 -- 注册",
            "title": "E2E测试 :: token 生命周期",
            "severity": "critical",
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

        # ---------- 2. 登录 ----------
        api_data = {"method": "POST", "path": "/api/auth/login"}
        request = {"json": {"username": uname, "password": password}}
        expected = {
            "status_code": 200,
            "json_fields": {
                "token_type": "bearer",
                "expires_in": "> 0",
                "access_token": "not_null",
            },
            "elapsed_lt": 2,
        }
        case_data = {
            "case_id": "E2E测试 -- 登录",
            "title": "E2E测试 :: token 生命周期",
            "severity": "critical",
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

        # ---------- 3. 改密码 ----------
        api_data = {"method": "POST", "path": "/api/auth/change-password"}
        request = {
            "json": {"old_password": password, "new_password": newpassword}
        }
        expected = {
            "status_code": 200,
            "json_fields": {"message": "密码修改成功"},
            "elapsed_lt": 2,
        }
        case_data = {
            "case_id": "E2E测试 -- 改密码",
            "title": "E2E测试 :: token 生命周期",
            "severity": "critical",
            "auth": True,
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

        # ---------- 3.1 旧密码登录应失败 ----------
        api_data = {"method": "POST", "path": "/api/auth/login"}
        request = {"json": {"username": uname, "password": password}}
        expected = {
            "status_code": 401,
            "json_fields": {"message": "用户名或密码错误"},
            "elapsed_lt": 2,
        }
        case_data = {
            "case_id": "E2E测试 -- 旧密码登录",
            "title": "E2E测试 :: token 生命周期",
            "severity": "critical",
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

        # ---------- 3.2 新密码登录应成功 ----------
        api_data = {"method": "POST", "path": "/api/auth/login"}
        request = {"json": {"username": uname, "password": newpassword}}
        expected = {
            "status_code": 200,
            "json_fields": {
                "token_type": "bearer",
                "expires_in": "> 0",
                "access_token": "not_null",
            },
            "elapsed_lt": 2,
        }
        case_data = {
            "case_id": "E2E测试 -- 新密码登录",
            "title": "E2E测试 :: token 生命周期",
            "severity": "critical",
            "request": request,
            "expected": expected,
        }
        run_case(client, api_data, case_data)

        # ---------- 4. 旧 token 改密后仍应有效 ----------
        api_data = {"method": "GET", "path": "/api/auth/me"}
        request = {}
        expected = {
            "status_code": 200,
            "json_fields": {"username": uname},
            "elapsed_lt": 2,
        }
        case_data = {
            "case_id": "E2E测试 -- 旧 token 改密后仍然有效",
            "title": "E2E测试 :: token 生命周期",
            "severity": "critical",
            "request": request,
            "auth": True,
            "expected": expected,
        }
        run_case(client, api_data, case_data)
