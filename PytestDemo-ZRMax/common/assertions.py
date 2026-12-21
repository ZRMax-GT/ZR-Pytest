# ============================================================
# 模块：common/assertions.py
# 作用：数据驱动的响应断言引擎
# ------------------------------------------------------------
# 整体流程：
#   YAML 里的 expected 字典 → ExpectEngine.run(expected) 逐条分发执行
#   → 每条断言生成一个 AssertResult（成功/失败都记录）
#   → execute() 时一次性汇总：全部通过返回 True，有失败则抛
#     AssertionError 并列出所有失败项（不是遇错即停）
# ============================================================

import re, allure
import logging
from dataclasses import dataclass
from typing import Any

import requests

# root logger 已在 conftest 里由 setup_logging() 配置好，
# 这里只 getLogger(__name__)（名字为 "common.assertions"），不重复加 handler
logger = logging.getLogger(__name__)


@dataclass
class AssertResult:
    """
    单条断言的执行结果记录。

    字段说明：
      name     : 断言名称，如 "data.role"、"header[X-Request-ID]"、"status_code"
      passed   : 该条断言是否通过
      actual   : 实际值（从响应里取出来的），失败报告里展示用
      expected : 期望值（YAML 里写的规则原文），失败报告里展示用
      message  : 附加信息，如 "取值失败: KeyError('xxx')"、"未知断言规则: xxx"
    """
    name: str
    passed: bool
    actual: Any = None
    expected: Any = None
    message: str = ""


def _dig(data, path: str):
    """
    按"点路径"从嵌套 JSON 里取值。

    参数：
        data : 已解析的响应 JSON（dict / list）
        path : 点路径字符串，如 "data.user.id" / "items.0.name"（数字段=列表索引）
               特殊约定：
               "$" 或 ""（空串）= 根路径，返回整个响应 JSON 本身。
               用于响应体整体是列表/标量的接口，如:
                   json_type: {"$": "list"}        # 整个 body 必须是列表
                   json_fields: {"$.0.name": "商品A"}  # 根列表第0项的name

    返回：路径对应的值（str / int / dict / list / None）
    异常：KeyError / IndexError / ValueError / TypeError
          （路径写错或字段缺失，由调用方捕获记为断言失败）
    """
    if path == "$" or path == "":          # 根路径约定: 返回整个响应体
        return data

    cur = data
    for key in path.split("."):
        if isinstance(cur, list):
            cur = cur[int(key)]
        else:
            cur = cur[key]
    return cur



class ExpectEngine:
    """
    断言引擎：消费 YAML 的 expected 字典，对一次 HTTP 响应执行全部断言。

    用法：
        resp = client.request(...)
        ExpectEngine(resp).run(case["expected"]).execute()

      .run(expected)  → 逐条分发执行，结果累积，不抛异常
      .execute()      → 全部通过返回 True；有失败抛 AssertionError
    """

    def __init__(self, response: requests.Response):
        """
        参数：
          response : requests 的 Response 对象。
                     引擎从中读取 status_code / json() / text / headers / elapsed
        """
        self.response = response
        self.results: list[AssertResult] = []
        logger.debug("初始化断言引擎, 响应状态码: %s", response.status_code)

    def run(self, expected: dict):
        """
        执行一组断言规则（来自 YAML 的 expected 字典）。

        参数：
          expected : 形如
              {
                "status_code": 201,
                "json_fields": {"code": 0, "data.role": "admin"},
                "json_match":  {"access_token": "正则"},
                "headers":     {"X-Request-ID": "not_empty"},
                "elapsed_lt": 2,
                "contains": "success"
              }

        行为：
          - 逐条执行，结果追加到 self.results（不中断）
          - key 不认识时记一条失败（避免 YAML 写错被静默跳过）
          - 返回 self，支持链式调用
        """
        logger.debug("开始执行断言, 规则数: %s, 规则 keys: %s",
                     len(expected), list(expected.keys()))
        for key, value in expected.items():
            if key == "status_code":
                self._assert_status_code(value)
                continue
            handler = getattr(self, f"_assert_{key}", None)
            if handler is None:
                # YAML 里写了引擎不支持的 key → 视为数据错误，立即记失败
                logger.error("未知断言规则: %s", key)
                self.results.append(AssertResult(key, False, message=f"未知断言规则: {key}"))
            else:
                handler(value)
        return self

    # ================= 各类断言实现 =================
    # 命名约定：_assert_<YAML中的key>，run() 靠这个约定自动分发。
    # 新增断言类型 = 新增一个 _assert_xxx 方法，YAML 即可用同名 key。

    def _assert_status_code(self, expected):
        """
        状态码断言。

        YAML 写法：
          status_code: 201              # 精确等于
          status_code: [200, 201]       # 任一即可
        """
        allowed = expected if isinstance(expected, list) else [expected]
        actual = self.response.status_code
        self.results.append(AssertResult(
            "status_code", actual in allowed, actual, allowed))

    def _assert_message(self, expected_msg: str):
        """错误 message 精确断言。YAML: message: "文件 xxx 的实体已丢失" """
        try:
            actual = self.response.json().get("message")
        except ValueError:
            actual = None
        self.results.append(AssertResult("message", actual == expected_msg,
                                         actual, expected_msg))

    def _assert_sha256(self, expected_sha: str):
        """下载体 sha256 断言。YAML: sha256: "{upload_sha256}" """
        import hashlib
        actual = hashlib.sha256(self.response.content).hexdigest()
        self.results.append(AssertResult("sha256", actual == expected_sha,
                                         actual, expected_sha))

    def _assert_content_disposition(self, rule: str):
        """YAML: content_disposition: attachment 或 not_empty"""
        actual = self.response.headers.get("Content-Disposition", "")
        ok = bool(actual) if rule == "not_empty" else rule in actual
        self.results.append(AssertResult("Content-Disposition", ok,
                                         actual[:100], rule))

    def _assert_json_fields(self, fields: dict):
        """
        JSON 字段断言（最常用）。

        YAML 写法 [写法1: code: 0是具体值比较]（写法2: key 是点路径，value 是比较规则，规则说明见 _compare）：
          json_fields:
            code: 0
            data.role: "admin"
            items.0.name: "商品A"
            expires_in: "> 0"
            data.id: not_null
        """
        for path, rule in fields.items():
            try:
                actual = _dig(self.response.json(), path)
                self._compare(path, actual, rule)
            except (KeyError, IndexError, ValueError, TypeError) as e:
                # 路径取值失败 = 断言失败（字段缺失或路径写错）
                logger.debug("json_fields 取值失败, 路径: %s, 原因: %s", path, e)
                self.results.append(AssertResult(path, False, message=f"取值失败: {e}"))

    def _assert_headers(self, fields: dict):
        """
        响应头断言。靶场每个响应都带 X-Request-ID，适合断言它存在。

        YAML 写法：
          headers:
            X-Request-ID: not_empty    # 存在且非空
            Content-Type: "application/json"   # 精确匹配
        """
        for name, rule in fields.items():
            actual = self.response.headers.get(name)
            if rule == "not_empty":
                ok, exp = bool(actual), "非空"
            else:
                ok, exp = actual == rule, rule
            self.results.append(AssertResult(f"header[{name}]", ok, actual, exp))

    def _assert_json_match(self, fields: dict):
        """
        JSON 字段正则断言。用于值动态、只断"形状"的场景，如 JWT token。

        YAML 写法：
          json_match:
            access_token: "^[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+$"

        注意：re.fullmatch 整串匹配，正则要写完整。
        """
        for path, pattern in fields.items():
            try:
                actual = str(_dig(self.response.json(), path))
                ok = re.fullmatch(pattern, actual) is not None
                self.results.append(AssertResult(
                    f"json[{path}] ~ {pattern}", ok, actual[:50], pattern))
            except (KeyError, IndexError, ValueError, TypeError) as e:
                logger.debug("json_match 取值失败, 路径: %s, 原因: %s", path, e)
                self.results.append(AssertResult(path, False, message=f"取值失败: {e}"))

    def _assert_contains(self, text):
        """
        响应文本包含断言。对整个 body 做子串匹配，
        适合 204 / 错误页等无结构化 JSON 的响应。

        YAML 写法：
          contains: "success"
        """
        body = self.response.text
        self.results.append(AssertResult(
            "contains", text in body, body[:200], text))

    def _assert_elapsed_lt(self, seconds):
        """
        响应耗时断言（性能红线），超过阈值记失败。

        YAML 写法：
          elapsed_lt: 2     # 必须在 2 秒内返回

        说明：阈值别设太紧，局域网 < 0.5s 易抖动误报。
        """
        actual = self.response.elapsed.total_seconds()
        self.results.append(AssertResult(
            "elapsed", actual < seconds, round(actual, 3), seconds))

    def _assert_json_type(self, rules: dict):
        """
        字段类型断言（值的内容/长度不限）。
        YAML 写法：
          json_type:
            items: list       # 必须是列表，空与不空都合法
            total: int
            next_id: int      # null 也算失败（类型不对）
            data: dict
            name: str
            "items.0.created_at": str  # 嵌套路径（数字段 = 列表索引）
        支持类型名：str int float bool list dict
        """
        TYPE_MAP = {"str": str, "int": int, "float": float,
                    "bool": bool, "list": list, "dict": dict}

        for path, type_name in rules.items():
            expected_cls = TYPE_MAP.get(type_name)
            if expected_cls is None:
                self.results.append(AssertResult(
                    f"type[{path}]", False, message=f"未知类型: {type_name}"))
                continue
            try:
                actual = _dig(self.response.json(), path)
                self.results.append(AssertResult(
                    f"type[{path}]",
                    isinstance(actual, expected_cls),
                    f"{type(actual).__name__}: {str(actual)[:50]}",
                    type_name,
                ))
            except (KeyError, IndexError, ValueError, TypeError) as e:
                self.results.append(AssertResult(
                    f"type[{path}]", False, message=f"取值失败: {e}"))

    # ================= 比较规则解析 =================

    # def _compare(self, name, actual, rule):
    #     """
    #     json_fields 的单字段比较入口。rule 的四种写法：
    #
    #       1. 任意 JSON 值 → 精确相等        例：code: 0
    #       2. "not_null"   → 非 None 即通过  例：data.id: not_null
    #       3. 双字符运算符 ">= 3" "!= x" 等
    #       4. 单字符运算符 "> 0" "< 10" 等
    #
    #     注意写法 3/4 运算符后必须有空格，右侧字面量由 eval 解析
    #     （YAML 是自己人写的，可信环境用 eval 换取表达力）。
    #     """
    #     if rule == "not_null":
    #         ok = actual is not None
    #     elif isinstance(rule, str) and rule[:2] in ("<=", ">=", "==", "!="):
    #         ok = self._op(rule[:2], actual, eval(rule[2:]))
    #     elif isinstance(rule, str) and rule[0] in "<>":
    #         ok = self._op(rule[0], actual, eval(rule[1:]))
    #     else:
    #         ok = actual == rule
    #     self.results.append(AssertResult(name, ok, actual, rule))
    def _compare(self, name, actual, rule):
        """
        json_fields 的单字段比较入口。rule 的写法：

        1. 任意 JSON 值 → 精确相等        例：code: 0
        2. 列表 → 任一匹配即通过（OR 语义） 例：name: ["iphone18", "机械键盘"]
        3. "not_null" → 非 None 即通过    例：data.id: not_null
        4. 双字符运算符 ">= 3" "!= x" 等
        5. 单字符运算符 "> 0" "< 10" 等

        注意 4/5 运算符后必须有空格，右侧字面量由 eval 解析。
        列表写法支持嵌套规则，如 [[200, 201], "not_null"] 里的每项仍按本规则解析。
        """
        # if isinstance(rule, list):
        #     # 列表 = 任一匹配即通过；列表内每一项仍按常规规则解析
        #     # （空列表视为规则错误，直接判失败）
        #     ok = any(self._match_one(actual, item) for item in rule) if rule else False
        #     self.results.append(AssertResult(name, ok, actual, rule))
        #     return
        if isinstance(rule, list):
            ok = any(self._match_one(actual, item) for item in rule)
            if not ok:
                self.results.append(AssertResult(
                    name, ok, actual, rule,
                    message=f"OR 语义: {len(rule)} 个候选无一匹配 actual "
                            f"(注意: 断言整体列表相等需嵌套列表 [[...]])"))
            else:
                self.results.append(AssertResult(name, ok, actual, rule))
            return

        ok = self._match_one(actual, rule)
        self.results.append(AssertResult(name, ok, actual, rule))

    def _match_one(self, actual, rule):
        """单条规则的解析（从原 _compare 主体抽出，供列表项复用）"""
        if rule == "not_null":
            return actual is not None
        if isinstance(rule, str) and rule[:2] in ("<=", ">=", "==", "!="):
            return self._op(rule[:2], actual, eval(rule[2:]))
        if isinstance(rule, str) and rule[0] in "<>":
            return self._op(rule[0], actual, eval(rule[1:]))
        return actual == rule

    @staticmethod
    def _op(op, a, b):
        """
        双目比较运算符表。

        参数：
          op : "<" ">" "<=" ">=" "==" "!=" 六选一
          a  : 左操作数（actual）
          b  : 右操作数（eval 出来的字面量）

        异常：类型不可比较（如 int 与 str 比大小）抛 TypeError，
              说明 YAML 规则与响应字段类型不匹配。
        """
        return {"<": a < b, ">": a > b, "<=": a <= b,
                ">=": a >= b, "==": a == b, "!=": a != b}[op]

    def execute(self):
        """
        收尾方法：汇总 self.results，决定用例成败。

        - 全部通过 → 返回 True
        - 有失败   → 抛 AssertionError，报告列出全部失败项（不是第一处就停）

        报告格式示例：
            [POST http://.../api/auth/login] 断言失败 2/4:
              ✗ code | actual=1001 expected=0
              ✗ data.role | actual=None expected='admin' 取值失败: ...
        """
        failures = [r for r in self.results if not r.passed]

        if failures:
            report = "\n".join(
                f"  {'✗' if not r.passed else '✓'} {r.name} | "
                f"actual={r.actual!r} expected={r.expected!r} {r.message}"
                for r in self.results
            )

            logger.error("断言失败 %s/%s\n%s",
                         len(failures), len(self.results), report
            )

            raise AssertionError(
                f"[{self.response.request.method} {self.response.url}] "
                f"断言失败 {len(failures)}/{len(self.results)}:\n{report}"
            )

        for r in self.results:
            allure.attach(f"{'✗' if not r.passed else '✓'} {r.name} | "
                          f"actual={r.actual!r} expected={r.expected!r} {r.message}",
                          name=f"断言-{r.name}",
                          attachment_type=allure.attachment_type.TEXT)

        logger.debug("断言全部通过, 共 %s 条", len(self.results))

        return True





