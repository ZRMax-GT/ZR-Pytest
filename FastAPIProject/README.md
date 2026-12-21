# FastAPI 练习靶场

一个给「接口自动化测试 / 性能测试」当靶子用的 FastAPI 服务：**数据全部存 JSON 文件，没有数据库**，
随时可以清空重来，适合用来练 Pytest 接口用例设计、JMeter 脚本与断言。

---

## 1. 快速开始

```powershell
# 项目根目录下
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
# 或者
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload
```

启动后：

- 交互式文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/health>
- 练习账号：`admin / admin123`、`demo / demo123`

**接口文档**：[`docs/接口文档.md`](./docs/接口文档.md)（静态版，报文都是实际运行抓取）
｜ 机器可读规范：[`docs/openapi.json`](./docs/openapi.json)
｜ 改完接口后重新导出：`.\.venv\Scripts\python.exe scripts\export_openapi.py`

IDEA 里直接运行 `main.py` 也能起（它导出的是 `app = create_app()`）。

---

## 2. 接口清单

前缀统一是 `/api`。**GET 公开，写接口要 Bearer token**——这样不做登录就能压查询链路，
做登录又能练「取 token → 关联到后续请求」。

| 方法 | 路径 | 鉴权 | 说明 |
| --- | --- | --- | --- |
| GET | `/` | - | 根路径，确认服务在 |
| GET | `/hello/{name}` | - | 模板遗留接口，最简单的 GET |
| GET | `/api/health` | - | 健康检查，返回条目数/文件数/启动时长 |
| POST | `/api/auth/login` | - | 用户名密码换 token，返回 `access_token` 与 `expires_in` |
| GET | `/api/auth/me` | token | 用 token 换当前用户名，验证 token 是否生效 |
| POST | `/api/items` | token | 创建条目，201 |
| POST | `/api/items/batch` | token | 批量创建，一次 1~50 条，201 返回数组 |
| GET | `/api/items` | - | 列表：`page` / `page_size` / `keyword` / `category` |
| GET | `/api/items/{id}` | - | 详情，不存在返回 404 |
| PUT | `/api/items/{id}` | token | 全量更新，字段缺失 422 |
| PATCH | `/api/items/{id}` | token | 局部更新；空 body / 全 null 返回 400 |
| DELETE | `/api/items/{id}` | token | 删除，204；不存在 404 |
| GET | `/api/items/meta/categories` | - | 分类枚举，给数据驱动用 |
| GET | `/api/items/meta/summary` | - | 统计：总数、分类分布、库存货值 |
| POST | `/api/files` | token | 上传（multipart/form-data，字段名 `file`，≤5MB），201 |
| GET | `/api/files` | - | 已上传文件列表 |
| GET | `/api/files/{file_id}` | - | 文件元信息 |
| GET | `/api/files/{file_id}/download` | - | 下载二进制流 |
| DELETE | `/api/files/{file_id}` | token | 删除文件，204 |

### 响应约定

**成功**：条目接口返回完整对象，带服务端生成的 `id`、`created_at`、`updated_at`（ISO 时间）。

**列表**统一结构，分页断言很好写：

```json
{"total": 3, "page": 1, "page_size": 2, "pages": 2, "items": [...]}
```

**失败**统一结构（401 / 404 / 400 / 422 / 413 / 500 都一样）：

```json
{
  "code": 422,
  "message": "请求参数校验失败",
  "detail": [{"loc": ["body", "price"], "msg": "...", "type": "greater_than_equal"}],
  "request_id": "9f2b1c3d4e5a6b7c"
}
```

**每个响应都带两个头**，日志与压测结果对账时用得上：

- `X-Request-ID`：请求进来时若自己带了就沿用，没带就生成
- `X-Process-Time-Ms`：服务端处理耗时

---

## 3. 数据长什么样

```
data/
├── items.json          # {"next_id": 4, "items": [ ... ]}
├── files.json          # {"files": [ 元信息 ... ]}
└── files/              # 上传的二进制实体，文件名 = {id}_{安全名}
```

- 条目 `id` 自增，重启后从 `next_id` 继续；列表**默认新的在前**。
- 写文件走「临时文件 + `os.replace`」，进程中途被杀也不会留下半截 JSON。
- 文件损坏或结构不对时自动重建为空集合，不会让服务直接崩。
- 进程内用锁串行化写操作；**多 worker（`--workers 2`）不做跨进程保证**，练习用单进程即可。

**把靶场归零**（两种都行）：

```powershell
# 1) 直接改文件（服务不用重启，每次请求都会重新读文件）
'{ "next_id": 1, "items": [] }' | Set-Content -LiteralPath .\data\items.json -Encoding utf8
'{ "files": [] }' | Set-Content -LiteralPath .\data\files.json -Encoding utf8
Remove-Item .\data\files\* -Force -ErrorAction SilentlyContinue

# 2) 删掉整个 data 目录，下次启动自动重建
Remove-Item .\data -Recurse -Force
```

---

## 4. 代码结构

```
FastAPIProject/
├── main.py                  # 启动入口（给 IDEA / uvicorn main:app 用）
├── app/
│   ├── main.py              # create_app()：中间件、异常处理、路由装配
│   ├── config.py            # Settings（环境变量可覆盖）
│   ├── models.py            # Pydantic 请求/响应模型 + 校验规则
│   ├── security.py          # HMAC 签名的轻量 token + 密码比对
│   ├── dependencies.py      # 依赖注入：配置、存储、Bearer 鉴权
│   ├── storage.py           # 条目 JSON 存储（原子写 + 锁）
│   ├── file_store.py        # 上传文件索引 + 二进制落盘
│   └── routers/
│       ├── health.py        # /health
│       ├── auth.py          # /auth/login、/auth/me
│       ├── items.py         # /items CRUD + 批量 + 统计
│       └── files.py         # /files 上传/列表/下载/删除
├── data/                    # 数据目录（无数据库，就是 JSON）
├── docs/
│   ├── 接口文档.md          # 静态接口文档：参数约束、真实报文、错误场景
│   └── openapi.json         # 导出的 OpenAPI 规范
├── scripts/
│   └── export_openapi.py    # 改了接口后重新导出 openapi.json
└── test_main.http           # IDEA 内置 HTTP Client 的调试脚本
```

几个刻意的设计，方便你写用例时对照：

- `create_app(settings)` 是工厂函数：同一个进程里能起多个配置不同的实例，数据目录可换。
- 每条业务路径都有明确的成功码与失败码，`422` 只在**参数校验**、`400` 只在**语义错**、`404` 只在**对象不存在**。
- 边界都收在 Pydantic 里：`price` 0~100000、`stock` 0~10000、`name` ≤50 且去空格后非空、`description` ≤200、
  `category` 只认 `book/food/tool/other`、列表 `page≥1`、`page_size≤200`（超过 200 先 422，超过 100 被配置压回 100）。
- 上传大小上限 5MB，超了返回 `413`。

---

## 5. 配置项（环境变量）

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `APP_DATA_DIR` | `<项目>/data` | 数据目录，测试时指到临时目录即可隔离 |
| `APP_ITEMS_FILE` | `items.json` | 条目文件名 |
| `APP_FILES_INDEX_FILE` | `files.json` | 上传索引文件名 |
| `APP_UPLOAD_DIR` | `files` | 上传实体子目录 |
| `APP_MAX_UPLOAD_BYTES` | `5242880` | 上传大小上限 |
| `APP_PAGE_SIZE_DEFAULT` | `10` | 列表默认每页条数 |
| `APP_PAGE_SIZE_MAX` | `100` | 列表每页上限（会压回） |
| `APP_SECRET_KEY` | `dev-secret-key-change-me` | token 签名密钥 |
| `APP_TOKEN_EXPIRE_MINUTES` | `60` | token 有效期（分钟） |
| `APP_ADMIN_PASSWORD` / `APP_DEMO_PASSWORD` | `admin123` / `demo123` | 练习账号密码 |
| `APP_ENABLE_DOCS` | `true` | 是否开放 `/docs` |
| `APP_ALLOW_PRIVATE_NETWORK` | `true` | 是否允许公网网页（豆包/Apifox 网页版）直连本机，关掉后浏览器会报 CORS rejected |

---

## 6. 遇到问题先看这里

### 网页版调试工具报「CORS request rejected」

现象：在豆包 / Apifox 等**网页版**接口调试工具里请求 `http://127.0.0.1:8000`，直接报
`CORS request rejected`，而服务端日志里**没有**这条请求。

原因：页面在公网域名下、目标是私有网络地址，浏览器的预检会带
`Access-Control-Request-Private-Network: true`；服务端若不回
`Access-Control-Allow-Private-Network: true`，预检就是 400（`Disallowed CORS private-network`），
请求根本到不了业务代码。本项目默认已放行（`APP_ALLOW_PRIVATE_NETWORK=true`）。

三种解法，任选：

1. 用服务端能力：确认启动时没把 `APP_ALLOW_PRIVATE_NETWORK` 设成 `false`，改完**重启**服务；
2. 换客户端：用桌面版调试工具、IDEA 的 HTTP Client、Postman、curl —— 这些都不受浏览器 CORS 限制；
3. 最省事：直接用 `/docs`（Swagger UI，同源，无跨域问题）。

### 登录接口返回 422，`detail` 指向 `body.username`

Body 类型选错了。除了上传接口是 `multipart/form-data`，其余接口**全都是 JSON**，
把调试工具里的 Body 标签页切到 `JSON` 再发。

---

## 7. 依赖

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

运行时只需 `fastapi` / `uvicorn` / `pydantic` / `python-multipart`（上传表单解析必需）。
`pytest`、`httpx`、`allure-pytest` 这些测试侧依赖已经装在 `.venv` 里，用不用随你。

---

## 8. 附：想练的点与对应接口

| 想练的 | 打哪里 |
| --- | --- |
| 冒烟 / 健康检查 | `GET /api/health`、`GET /` |
| 单接口 CRUD 与状态码 | `/api/items` 全组 |
| 参数化异常用例（422） | `POST /api/items` 各种非法值、列表各种非法 `page` |
| 登录态与 token 关联 | `POST /api/auth/login` → 拿 `access_token` → 带 `Authorization` 调写接口 |
| token 失效场景 | 改一位签名 / 换 `APP_SECRET_KEY` / 把 `APP_TOKEN_EXPIRE_MINUTES` 设成 0 |
| 分页、过滤、排序断言 | `GET /api/items?page=2&page_size=2&category=book&keyword=xxx` |
| 数据校验（二次读取） | 增改后用 `GET` 复核，或直接读 `data/items.json` |
| 上传 / 下载 | `POST /api/files`、`GET /api/files/{id}/download`，下载后用 sha256 对比 |
| 性能差异与断言 | 每个响应都有 `X-Process-Time-Ms`；批量接口和单条接口的耗时差别很直观 |
