# ============================================================
# 模块：common/allure_helper.py
# 作用：统一设置 allure 动态标注（数据驱动）
#       yaml 用例元信息 → 运行时打标，参数化用例各自生效
# ============================================================
import allure
import logging

logger = logging.getLogger(__name__)

# allure 合法的 5 个严重级别
VALID_SEVERITY = {"blocker", "critical", "normal", "minor", "trivial"}


def apply_case_labels(cases: dict):
    """
    从用例 dict 统一设置 allure 动态标注。
    用例函数开头调用一次即可，替代散落各处的 @allure.xxx 装饰器。

    支持的 yaml 字段（全部可选，除 title 外）：
      title    : 用例标题（必填）
      severity : blocker / critical / normal / minor / trivial，缺省 normal
      issue    : 关联 bug 链接 id
      feature  : 功能模块（可覆盖类上的静态标注）
      story    : 用户故事
      tag      : 标签（str 或 list）

    用法：
      def test_xxx(self, cases):
          apply_case_labels(cases)
          ...
    """
    # ---- severity：非法值兜底，避免手误让报告错乱 ----
    severity = str(cases.get("severity", "normal")).lower()
    if severity not in VALID_SEVERITY:
        logger.warning("无效 severity: %s（用例: %s），回退为 normal",
                       severity, cases.get("case_id"))
        severity = "normal"
    allure.dynamic.severity(severity)

    # ---- 标题 ----
    allure.dynamic.title(cases.get("title", cases.get("case_id", "未命名用例")))

    # ---- 可选标注：yaml 里写了才设置 ----
    if cases.get("feature"):
        allure.dynamic.feature(cases["feature"])
    if cases.get("story"):
        allure.dynamic.story(cases["story"])
    if cases.get("issue"):
        allure.dynamic.issue(cases["issue"])

    tags = cases.get("tag", [])
    if isinstance(tags, str):
        tags = [tags]
    for t in tags:
        allure.dynamic.tag(t)

    logger.debug("已应用用例标注: case_id=%s severity=%s",
                 cases.get("case_id"), severity)
