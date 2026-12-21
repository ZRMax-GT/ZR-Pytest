"""业务流：用户生命周期
主流程：注册 → 登录 → me → 改密 → 新旧密码验证 → 注销 → 注销后验证
异常分支：重复注册 / 旧密码错 / 缺 token / 伪造 token / 短密码 —— 互相独立，各自一个小函数
"""
import allure
import pytest

from common.case_runner import attach_response

attach = attach_response  # 偷懒别名，用于挂报告


@allure.feature("业务流")
@allure.story("用户生命周期")
class TestUserLifecycle:

    # =====================================================
    # 主流程：一个函数一条完整闭环
    # =====================================================
    @allure.title("用户完整生命周期：注册→登录→改密→注销→注销后验证")
    def test_user_full_lifecycle(self, client, unique_username, check):
        pwd_old, pwd_new = "oldpass123", "newpass456"

        with allure.step("1. 注册新用户"):
            resp = client.request(path="/api/auth/register", method="POST",
                                  json={"username": unique_username, "password": pwd_old})
            attach(resp)
            check(resp, status=201, fields={"username": unique_username})

        with allure.step("2. 登录拿 token"):
            resp = client.request(path="/api/auth/login", method="POST",
                                  json={"username": unique_username, "password": pwd_old})
            attach(resp)
            check(resp, status=200, fields={
                "username": unique_username,
                "expires_in": 3600,
                "token_type": "bearer",
            })
            token = resp.json()["access_token"]

        with allure.step("3. token 换身份，用户名一致"):
            resp = client.request(path="/api/auth/me", method="GET",
                                  headers={"Authorization": f"Bearer {token}"})
            attach(resp)
            check(resp, status=200, fields={"username": unique_username})

        with allure.step("4. 改密"):
            resp = client.request(path="/api/auth/change-password", method="POST",
                                  headers={"Authorization": f"Bearer {token}"},
                                  json={"old_password": pwd_old, "new_password": pwd_new})
            attach(resp)
            check(resp, status=200)

        with allure.step("5. 旧密码登录 401，文案与账号不存在相同（业务规则）"):
            resp = client.request(path="/api/auth/login", method="POST",
                                  json={"username": unique_username, "password": pwd_old})
            attach(resp)
            check(resp, status=401, message="用户名或密码错误")

        with allure.step("6. 新密码登录成功"):
            resp = client.request(path="/api/auth/login", method="POST",
                                  json={"username": unique_username, "password": pwd_new})
            attach(resp)
            check(resp, status=200)
            new_token = resp.json()["access_token"]

        with allure.step("7. 注销账号"):
            resp = client.request(path="/api/auth/me", method="DELETE",
                                  headers={"Authorization": f"Bearer {new_token}"})
            attach(resp)
            check(resp, status=204)

        with allure.step("8. 注销后旧 token 访问 me 必须 401"):
            resp = client.request(path="/api/auth/me", method="GET",
                                  headers={"Authorization": f"Bearer {new_token}"})
            attach(resp)
            check(resp, status=401, message="用户不存在或已注销")

        with allure.step("9. 注销后无法再登录"):
            resp = client.request(path="/api/auth/login", method="POST",
                                  json={"username": unique_username, "password": pwd_new})
            attach(resp)
            check(resp, status=401)

    # =====================================================
    # 异常分支：互相独立，各自用 fixture 造前置，一个函数一个关注点
    # =====================================================
    @allure.title("重复注册已存在用户名返回 409")
    def test_register_duplicate(self, client, registered_user, check):
        # 直接拿 registered_user 的用户名重复注册，期望 409
        resp = client.request(path="/api/auth/register", method="POST",
                              json={"username": registered_user["username"],
                                    "password": "whatever123"})
        attach(resp)
        check(resp, status=409,
              message=f"用户名 {registered_user['username']} 已被占用")

    @allure.title("旧密码错误时改密失败返回 400")
    def test_change_password_wrong_old_pwd(self, client, user_token, check):
        resp = client.request(path="/api/auth/change-password", method="POST",
                              headers={"Authorization": f"Bearer {user_token}"},
                              json={"old_password": "wrong_pwd", "new_password": "new123456"})
        attach(resp)
        check(resp, status=400, message="旧密码错误")

    @allure.title("缺少 Authorization 访问 me 返回 401")
    def test_me_without_token(self, client, check):
        resp = client.request(path="/api/auth/me", method="GET")
        attach(resp)
        check(resp, status=401, message="缺少 Authorization: Bearer <token>")

    @pytest.mark.xfail(reason="服务端暂未实现token格式校验，待后端修复后转正", strict=False)
    @allure.title("伪造 token 访问 me 返回 401")
    def test_me_with_forged_token(self, client, check):
        resp = client.request(path="/api/auth/me", method="GET",
                              headers={"Authorization": "Bearer fake.token.xxx"})
        attach(resp)
        check(resp, status=401, message="用户不存在或已注销")

    @pytest.mark.xfail(reason="服务端暂未实现密码长度校验，待后端修复后转正", strict=False)
    @allure.title("注册密码少于 8 位返回 422")
    def test_register_short_password(self, client, unique_username, check):
        resp = client.request(path="/api/auth/register", method="POST",
                              json={"username": unique_username, "password": "123"})
        attach(resp)
        check(resp, status=422)
