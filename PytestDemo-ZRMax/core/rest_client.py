import re
import requests
import logging

from string import Template
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)

# 只对幂等方法重试是安全默认；POST 默认不重试（避免重复下单等副作用）
RETRY_POLICY = Retry(
    total=3,  # 总重试次数
    backoff_factor=0.5,  # 间隔: 0.5s, 1s, 2s
    status_forcelist=[429, 502, 503, 504],  # 这些状态码触发重试
    allowed_methods=["GET", "PUT", "DELETE", "HEAD", "OPTIONS"],  # POST 不重试
)

DEFAULT_TIMEOUT = 10  # 单位秒，必须设！不设超时是回归测试 hang 死的头号元凶
PATH_PARAM_RE = re.compile(r"\{(\w+)\}")  # 匹配 {xxx} 占位符


class ApiClient:
    def __init__(self, api_root_url, timeout: float = DEFAULT_TIMEOUT):
        self.api_root_url = api_root_url
        self.timeout = timeout
        self.session = requests.session()
        self.token = None
        adapter = HTTPAdapter(max_retries=RETRY_POLICY, pool_maxsize=10)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        self.session.headers.update({"User-Agent": "PytestDemo-ZRMax/1.0"})

    def build_url(self, path: str, path_params: dict | None = None) -> str:
        if path.startswith(("http://", "https://")):
            raise ValueError("path must be relative")
        if ".." in path:
            raise ValueError("path traversal detected")

        # ✅ 新增：渲染路径参数 /api/items/{item_id} -> /api/items/1
        if path_params:
        # 用字典逐个替换 {xxx}
            path = PATH_PARAM_RE.sub(
                lambda m: str(path_params[m.group(1)]),
                path,
            )

        # ✅ 新增：校验渲染后不应残留占位符，防止 404 后排查半天
        leftover = PATH_PARAM_RE.findall(path)
        if leftover:
            raise ValueError(
                f"path 中存在未提供的路径参数 {leftover}，"
                f"请在用例的 path_params 中提供。path={path}"
            )

        return f"{self.api_root_url.rstrip('/')}/{path.lstrip('/')}"


    def set_token(self, token: str):
        # 设置 self.token 的值
        self.token = token
        logger.debug("Token set: %s...", token[:8] if token else token)


    # 显式调用
    def clear_token(self):
        self.token = None

    def _extract_token(self, response) -> str | None:
        """从 2xx 响应体提取 access_token，取不到/结构不符返回 None"""
        if not (200 <= response.status_code < 300):
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        return payload.get("access_token") if isinstance(payload, dict) else None

    def request(self, path, method, data=None, json=None, auth=False, path_params=None, **kwargs):
        method = method.strip().upper()
        if path_params:
            url = self.build_url(path, path_params)
        else:
            url = self.build_url(path)

        headers = kwargs.pop("headers", {}) or {}

        # 如果 auth 为 True, 且 self.token 不为 None, 则此次请求携带 token
        if auth and self.token:
            headers.setdefault("Authorization", f"Bearer {self.token}")
        # 如果 auth 为 False, 不论 self.token 是不是 None, 此次请求不携带 token


        logger.debug("Request: %s %s | data=%s | json=%s | params=%s",
                     method, path, data, json, kwargs.get("params"))
        try:
            response = self.session.request(
                method, url, data=data, json=json, headers=headers,
                timeout=kwargs.pop("timeout", self.timeout),  # 允许单次覆盖
                **kwargs)
        except requests.exceptions.Timeout:
            logger.error("Request timeout: %s %s", method, url)
            raise

        token = self._extract_token(response)
        if token:
            self.set_token(token)



        logger.info("Response: %s %s", response.status_code, url)
        return response

    def get(self, path, **kwargs):
        return self.request(path, "GET", **kwargs)

    def post(self, path, data=None, json=None, **kwargs):
        return self.request(path, "POST", data, json, **kwargs)

    def put(self, path, data=None, **kwargs):
        return self.request(path, "PUT", data, **kwargs)

    def delete(self, path, **kwargs):
        return self.request(path, "DELETE", **kwargs)

    def patch(self, path, data=None, **kwargs):
        return self.request(path, "PATCH", data, **kwargs)
