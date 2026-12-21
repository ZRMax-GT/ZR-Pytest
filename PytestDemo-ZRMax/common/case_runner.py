# common/case_runner.py
import json
import requests
import allure
import mimetypes


from typing import Any
from core.rest_client import ApiClient
from common.assertions import ExpectEngine
from common.allure_helper import apply_case_labels
from pathlib import Path


FILES_DIR = Path(__file__).resolve().parent.parent / "data" / "files"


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
    # requests multipart 格式: {字段名: (文件名, 文件对象, Content-Type)}
    return {field_name: (filename, open(file_path, "rb"), content_type)}



def safe_body(resp) -> Any:
    """非空且是 JSON 才解析, 否则返回截断文本/占位"""
    if not resp.content:
        return "<empty body>"
    try:
        return resp.json()
    except ValueError:
        content_type = resp.headers.get("Content-Type", "")   # ← 改这里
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



def assert_response(resp, expected: dict, step_name: str = "执行断言"):
    """E2E 场景：对已有响应执行 expected 断言 + 挂报告"""
    attach_response(resp)
    with allure.step(step_name):
        ExpectEngine(resp).run(expected).execute()
    return resp


def run_case(client: ApiClient, api_data: dict, case: dict, context: dict | None = None) -> "requests.Response":
    """
    数据驱动用例的标准执行流程：
    1. 标注用例（case_id/severity）
    2. 发送请求（自动透传 path_params / params / json / data / auth）
    3. 挂响应附件 + 用例附件
    4. 执行 expected 断言

    参数：
        client   : 已初始化的 ApiClient
        api_data : YAML 中接口级配置（path / method）
        cases    : YAML 中单个用例（request / path_params / auth / expected）
    """
    req = case.get("request", {}) or {}
    apply_case_labels(case)
    files = _build_upload(req)

    if context:
        case = _render(case, context)  # 占位符替换归 runner 管
    with allure.step(
        f"发送请求: {api_data['method']} {api_data['path']} "
        f"[{case.get('case_id')}]"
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

        attach_response(resp)
        attach_case(case)

        with allure.step("执行断言"):
            ExpectEngine(resp).run(case["expected"]).execute()

    return resp




def run_e2e_case(resp, expected: dict, case_id: str = "",
                 severity: str = "normal", step_name: str = "执行断言"):
    """
    E2E 执行器：对已发出去的响应执行断言 + 挂报告 + 标注
    与 run_case 的分工：
      run_case      = runner 发请求 + runner 断言（数据驱动）
      run_e2e_case  = 用例自己发请求，runner 只负责断言和报告
    """
    # apply_case_labels({})
    if case_id:
        allure.dynamic.id(case_id)
        allure.dynamic.severity(severity)

    attach_response(resp)
    with allure.step(step_name):
        ExpectEngine(resp).run(expected).execute()
    return resp
