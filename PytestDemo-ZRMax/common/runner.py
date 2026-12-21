# common/case_runner.py
"""
用例执行器（Runner）

设计说明
========
run_case 的历史问题是"职能过多"：标注 + 发请求 + 挂附件 + 断言全在一个函数里，
导致 E2E 场景（请求由 API 层发出，runner 只拿到响应）无法复用。

本模块的重构方案：
1. 原子能力收敛为 Runner 的私有方法（_open_case_step / _attach / _verify），
   任何策略都必须复用它们，保证 allure 报告层级同构：
       ✓ case_id（带标注）
         ├─ attach: 响应原文
         ├─ attach: 用例数据（数据驱动才有）
         └─ ✓ 执行断言
2. 执行策略 = 独立的 _run_from_xxx 方法 + 注册表判据。
   run_case 只做调度：读实参 -> 匹配判据 -> 分发。新增策略 = 新方法 + 一行注册，
   调度器与存量策略零修改（开闭原则）。
3. 兼容性：模块级的 run_case / run_e2e_case / assert_response 保留原签名，
   内部转调 Runner，存量调用不需要改任何代码。
"""
import json
import mimetypes
from pathlib import Path
from typing import Any, Callable

import allure
import requests

from core.rest_client import ApiClient
from common.assertions import ExpectEngine
from common.allure_helper import apply_case_labels

FILES_DIR = Path(__file__).resolve().parent.parent / "data" / "files"


# ======================================================================
# 工具函数（与原文件保持一致，未改动）
# ======================================================================

def _build_upload(req: dict):
    """case 的 request 里声明了 upload_file 时，构造 requests 的 files 参数"""
    filename = req.get("upload_file", "")
    if not filename:
        return None
    file_path = FILES_DIR / filename
    if not file_path.exists():
        raise FileNotFoundError(f"测试文件不存在: {file_path}")
    field_name = req.get("file_field", "file")
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return {field_name: (filename, open(file_path, "rb"), content_type)}


def safe_body(resp) -> Any:
    """非空且是 JSON 才解析, 否则返回截断文本/占位"""
    if not resp.content:
        return "<empty body>"
    try:
        return resp.json()
    except ValueError:
        content_type = resp.headers.get("Content-Type", "")
        if "text" in content_type:
            return resp.text[:200]
        return f"<binary {len(resp.content)} bytes>"


def attach_response(resp, name: str = "响应原文"):
    """把响应的 url/状态码/内容 挂到 allure 报告"""
    allure.attach(
        json.dumps(
            {"url": resp.url, "status": resp.status_code, "body": safe_body(resp)},
            ensure_ascii=False, indent=2,
        ),
        name=name,
        attachment_type=allure.attachment_type.JSON,
    )


def attach_case(cases: dict, name: str = "用例数据"):
    """把用例原文挂到 allure 报告"""
    allure.attach(
        json.dumps(cases, ensure_ascii=False, indent=2),
        name=name,
        attachment_type=allure.attachment_type.JSON,
    )


def _render(obj, ctx: dict):
    """把字符串里的 {key} 占位符替换为上下文值, 递归处理 dict。"""
    if isinstance(obj, str):
        return obj.format(**ctx)
    if isinstance(obj, dict):
        return {k: _render(v, ctx) for k, v in obj.items()}
    return obj


# ======================================================================
# Runner：原子能力 + 策略 + 注册表调度
# ======================================================================

class Runner:
    """
    统一用例执行器。

    报告结构三条纪律（所有策略必须遵守）：
      1. step 必须由 _open_case_step 开启（保证标注 + 嵌套归属）
      2. 响应/用例附件必须经 _attach（保证附件格式统一、归属在 step 下）
      3. 断言必须包在 allure.step 内（_verify 已封装）

    策略注册表：
      _STRATEGIES 是 [(判据函数, 分发函数)] 列表，run_case 按注册顺序
      首个命中的判据执行。新增策略 = 写一个 _run_from_xxx + 在 _STRATEGIES
      加一行，不需要修改 run_case。
    """

    def __init__(self):
        # 注册表在实例化时构建，方便子类扩展/覆写
        self._strategies: list[tuple[Callable, Callable]] = [
            # --- 策略1: E2E ---
            # 判据：传入了 resp（响应已由 API 层发出） -> 交给 _run_from_response
            # 分发所需实参：resp, expected, case(可选)
            (
                lambda kw: kw.get("resp") is not None,
                lambda kw: self._run_from_response(
                    kw["resp"], kw["expected"], kw.get("case") or {},
                ),
            ),
            # --- 策略2: 数据驱动（存量接口测试） ---
            # 判据：传入了 client + api_data -> 交给 _run_from_data
            # 分发所需实参：client, api_data, case, context(可选)
            (
                lambda kw: kw.get("client") is not None and kw.get("api_data") is not None,
                lambda kw: self._run_from_data(
                    kw["client"], kw["api_data"],
                    kw.get("case") or {}, kw.get("context"),
                ),
            ),
        ]

    # ------------------------------------------------------------------
    # 原子能力（私有，不对外；三条报告纪律的落地处）
    # ------------------------------------------------------------------

    def _open_case_step(self, case: dict, step_name: str = ""):
        """标注用例（case_id/severity）+ 开启归属 step。

        返回 allure.step 上下文，调用方必须用 with 使用：
            with self._open_case_step(case): ...
        """
        apply_case_labels(case)
        name = step_name or case.get("case_id", "未命名用例")
        return allure.step(name)

    def _attach(self, resp, case: dict, attach_case_data: bool = True):
        """挂响应附件；数据驱动场景额外挂用例原文。"""
        attach_response(resp)
        if attach_case_data and case:
            attach_case(case)

    def _verify(self, resp, expected: dict):
        """执行 expected 断言，包在固定的 '执行断言' step 内。"""
        with allure.step("执行断言"):
            ExpectEngine(resp).run(expected).execute()

    # ------------------------------------------------------------------
    # 策略实现
    # ------------------------------------------------------------------

    def _run_from_data(self, client: ApiClient, api_data: dict,
                       case: dict, context: dict | None = None) -> requests.Response:
        """数据驱动策略：runner 负责发请求（原 run_case 的全部逻辑）。

        实参：client 已初始化的 ApiClient
              api_data YAML 接口级配置（path / method）
              case    YAML 单用例（request / path_params / auth / expected）
              context 占位符渲染上下文
        """
        req = case.get("request", {}) or {}
        if context:
            case = _render(case, context)  # 占位符替换归 runner 管
        files = _build_upload(req)

        with self._open_case_step(
            case,
            step_name=f"发送请求: {api_data['method']} {api_data['path']} "
                      f"[{case.get('case_id')}]",
        ):
            resp = client.request(
                path=api_data["path"],
                method=api_data["method"],
                path_params=case.get("path_params"),
                auth=case.get("auth", False),
                json=req.get("json"),
                data=req.get("data"),
                params=req.get("params"),
                files=files,
            )
            self._attach(resp, case, attach_case_data=True)
            self._verify(resp, case["expected"])
        return resp

    def _run_from_response(self, resp, expected: dict, case: dict) -> requests.Response:
        """E2E 策略：请求已由 API 层（如 AuthAPI.register）发出，
        runner 只负责 标注 + 挂附件 + 断言（原 run_e2e_case 的逻辑）。

        实参：resp    API 层返回的响应对象
              expected 期望断言 dict（结构与数据驱动的 expected 一致）
              case    {"case_id": ..., "severity": ...}，可传空 dict
        """
        with self._open_case_step(case):
            self._attach(resp, case, attach_case_data=False)
            self._verify(resp, expected)
        return resp

    # ------------------------------------------------------------------
    # 调度器
    # ------------------------------------------------------------------

    def run_case(self, **kwargs) -> requests.Response:
        """统一入口（调度器）：按注册表判据分发到具体策略。

        用法一 —— 数据驱动（接口测试，与旧签名等价）：
            runner.run_case(client=client, api_data=api_data,
                            case=case_data, context=None)

        用法二 —— E2E（响应已由 API 层发出）：
            runner.run_case(resp=resp,
                            expected={"status_code": 201,
                                      "json_fields": {"username": uname},
                                      "elapsed_lt": 2},
                            case={"case_id": "E2E测试 -- 注册",
                                  "severity": "critical"})

        判据未命中时直接抛 TypeError —— 宁可第一行炸掉，绝不静默猜策略。
        """
        for detector, dispatcher in self._strategies:
            if detector(kwargs):
                return dispatcher(kwargs)
        raise TypeError(
            f"run_case 无法识别的实参组合: {sorted(kwargs)}。"
            f"支持的组合: [resp+expected(+case)] 或 "
            f"[client+api_data+case(+context)]"
        )


# ======================================================================
# 模块级兼容层：保留旧函数签名，存量调用零改动
# ======================================================================

_runner = Runner()


def run_case(client: ApiClient = None, api_data: dict = None, case: dict = None,
             context: dict | None = None, resp=None, expected: dict = None) -> requests.Response:
    """
    兼容入口，两种用法均可：

    1. 旧接口测试用法（完全不变）：
        run_case(client, api_data, case_data)          # 位置参数照常可用

    2. 新 E2E 用法：
        run_case(resp=resp, expected={...},
                 case={"case_id": "...", "severity": "critical"})
    """
    return _runner.run_case(
        client=client, api_data=api_data, case=case,
        context=context, resp=resp, expected=expected,
    )


def run_e2e_case(resp, expected: dict, case_id: str = "",
                 severity: str = "normal",
                 step_name: str = "执行断言") -> requests.Response:
    """旧 E2E 入口，签名不变；内部等价于 run_case 的 E2E 策略。

    优先使用新写法：
        run_case(resp=resp, expected=expected,
                 case={"case_id": case_id, "severity": severity})
    """
    return run_case(
        resp=resp, expected=expected,
        case={"case_id": case_id, "severity": severity},
    )


def assert_response(resp, expected: dict, step_name: str = "执行断言") -> requests.Response:
    """旧 E2E 断言函数，签名不变（保留以防有直接调用）。"""
    attach_response(resp)
    with allure.step(step_name):
        ExpectEngine(resp).run(expected).execute()
    return resp
