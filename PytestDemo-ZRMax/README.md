# PytestDemo-ZRMax — 接口自动化测试框架

针对 FastAPI 示例服务（用户认证 / 商品条目 / 文件管理 三个模块）搭建的 **pytest 接口自动化框架**。
支持「YAML 数据驱动单接口测试」与「Python 编排 E2E 业务流测试」两种形态，统一输出 Allure 报告，
内置自研断言引擎、测试数据快照自动还原，目标是让接口自动化从「能跑」走到「可复现、可验证、可展示」。

---

## 技术栈

| 类别 | 选型 |
| --- | --- |
| 语言 | Python 3.10+ |
| 测试框架 | pytest |
| HTTP 客户端 | requests（urllib3 重试策略） |
| 数据驱动 | PyYAML |
| 测试报告 | Allure2（allure-pytest + allure 命令行） |

---

## 被测服务

FastAPI 示例服务，默认地址 `http://127.0.0.1:8000`，覆盖三个模块：

- **认证**：注册 / 登录 / me / 改密 / 注销 / 登出
- **条目**：创建 / 详情 / 列表 / 局部修改 / 全量修改 / 删除 / 批量创建 / 汇总
- **文件**：上传 / 下载 / 列表 / 元信息 / 删除

---

## 项目结构

```text
PytestDemo-ZRMax/
├── run.py                 # 一键运行入口：清理旧结果 → 跑 pytest → 生成并打开 Allure 报告
├── pytest.ini             # pytest 配置：testpaths / markers / addopts
├── conftest.py            # 根 conftest：日志初始化、读取 pytest.ini 的 log_cli
│
├── config/
│   └── setting.ini        # 环境配置：被测地址、数据快照路径、测试账号模板
│
├── core/
│   └── rest_client.py     # ApiClient：HTTP 客户端（超时 / 重试 / token 自动提取 / 路径参数渲染）
│
├── common/
│   ├── runner.py          # Runner：用例执行器（数据驱动 + E2E 两种策略，注册表调度）
│   ├── case_runner.py     # 兼容层：run_case / run_e2e_case / assert_response（保留旧签名）
│   ├── assertions.py      # ExpectEngine：自研断言引擎（多类规则，失败一次性汇总）
│   ├── data_helper.py     # ReadFileData：读取 YAML / ini
│   ├── allure_helper.py   # 动态 Allure 标注（feature / story / title / severity / case_id）
│   ├── data_snapshot.py   # DataSnapshot：测试前快照数据，测试后还原，避免脏数据残留
│   └── logger.py          # 日志配置（控制台 + 文件）
│
├── data/
│   ├── api/               # 接口契约描述（auth / items / files 的 method / path / auth）
│   ├── files/             # 上传测试用的样本文件
│   ├── test_user.yaml     # 认证模块用例数据（数据驱动）
│   ├── test_item.yaml     # 条目模块用例数据（数据驱动）
│   └── item_list.yaml     # E2E 汇总一致性用例的批量条目数据
│
├── testcases/
│   ├── conftest.py        # session 级 fixture：client / auth_client / data_backup 及工厂 fixture
│   ├── api_test/          # 单接口数据驱动测试（YAML + parametrize）
│   │   └── conftest.py
│   └── scenario_test/     # E2E 业务流测试（Python 编排 + 函数级状态工厂）
│       └── conftest.py
│
└── report/                # Allure 原始结果（results）与生成的静态报告（allure-report），运行后生成
```

---

## 核心设计

1. **分层架构，数据与代码分离**
   `core` 负责通信，`common` 提供框架能力，`data` 存放用例数据，`testcases` 只写用例。
   新增接口只需加 YAML，新增业务流只写 Python，互不干扰。

2. **YAML 数据驱动**
   接口级配置（`method` / `path`）与单用例（`request` / `path_params` / `auth` / `expected`）分离，
   通过 `parametrize` 批量驱动，同一份模板覆盖正向、反向、边界用例。

3. **自研断言引擎 `ExpectEngine`**
   消费 YAML 的 `expected` 字典，支持 `status_code`、`json_fields`、`json_type`、`json_match`、
   `headers`、`elapsed_lt` 等规则；**失败一次性汇总抛出**，而非遇错即停，一次跑完能看到全部问题。

4. **Runner 策略模式**
   统一报告层级（case_id → 响应附件 → 用例数据 → 执行断言），用注册表分发两种策略：
   - 数据驱动：Runner 负责发请求 + 断言
   - E2E：请求已由流程发出，Runner 只负责标注 + 挂附件 + 断言

5. **测试数据快照自动还原**
   `data_backup` fixture 在 session 开始前备份被测服务的 JSON 数据文件与文件目录，
   session 结束后还原，保证用例可重复运行、不残留脏数据。

6. **Allure 动态标注**
   按用例自动设置 `feature` / `story` / `title` / `severity` / `case_id`，请求与响应自动挂附件，
   失败时可在报告中直接定位。

---

## 快速开始

### 环境要求

- Python 3.10+
- 被测 FastAPI 服务运行在 `127.0.0.1:8000`
- [Allure 命令行](https://allurereport.org/docs/install/)（生成报告需要 Java 运行环境）

### 安装依赖

```bash
pip install pytest requests PyYAML allure-pytest urllib3
```

> 推荐将上述依赖写入 `requirements.txt` 后执行 `pip install -r requirements.txt`，便于环境复现。

### 配置

编辑 `config/setting.ini`：

| 配置项 | 说明 |
| --- | --- |
| `api_root_url` | 被测服务地址 |
| `backup_manager_json_list` | 被测服务的 JSON 数据文件列表（快照还原用） |
| `backup_manager_dirs_list` | 被测服务的文件目录列表（快照还原用） |
| `files_store_dir` | 被测服务的文件存储目录 |
| `uname` / `email` / `password` / `newpassword` | 测试账号模板（运行时会拼接时间戳保证唯一） |

### 运行

```bash
# 一键运行（按 pytest.ini 的 testpaths）+ 生成并自动打开 Allure 报告
python run.py

# 只跑冒烟集（可透传任意 pytest 参数：-m / -k / 文件路径等）
python run.py -m smoke

# 跑指定目录或文件
python run.py testcases/scenario_test
python run.py testcases/api_test/test_01_register.py -k register

# CI 环境：只生成报告，不启动本地服务（allure open 是常驻进程，会挂住流水线）
python run.py --ci

# 直接用 pytest（不生成报告）
pytest testcases/api_test -m smoke -v
```

### 用例标记（markers）

| 标记 | 含义 |
| --- | --- |
| `smoke` | 冒烟测试集 |
| `blocker` / `critical` / `normal` / `minor` / `trivial` | 用例严重级别 |
| `single` / `multiple` / `negative` | 用例分类 |

---

## 测试报告

- `report/results`：pytest 产出的 Allure 原始结果
- `report/allure-report`：生成的静态 HTML 报告

`run.py` 会自动生成并打开报告；也可手动操作：

```bash
allure generate report/results -o report/allure-report --clean
allure open report/allure-report
```

---

## 注意事项

- 运行前请确认被测服务已启动；`auth_client` 依赖 `admin / admin123` 账号存在。
- 数据快照会读写被测服务的数据文件，**运行中请勿手动编辑被测数据**，session 结束会自动还原。
- 运行日志输出到 `logs/` 目录，排查用例失败时可结合日志与 Allure 附件定位。
