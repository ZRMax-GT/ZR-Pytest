
"""
一键运行测试并生成 allure 报告。

用法：
    python run.py                          # 跑 pytest.ini 中 testpaths 指定的目录 + 生成报告 + 自动打开
    python run.py -m smoke                 # 只跑冒烟集（透传任意 pytest 参数）
    python run.py testcases/test_auth.py -k register   # 跑指定文件/用例（临时覆盖 testpaths）
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from common.logger import setup_logging
from app.config import get_settings

# ============================ 路径配置 ============================
BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "report" / "results"        # pytest 产出的原始结果 json
REPORT_DIR = BASE_DIR / "report" / "allure-report"   # allure 生成的最终报告

# 测试范围由 pytest.ini 的 testpaths 统一控制（数据与代码分离）：
# run.py 不传参数时不额外指定路径，pytest 自动读取 ini 的 testpaths；
# 传了参数则完全透传（如 -m smoke、指定文件、-k 过滤等）。


def run(cmd: list) -> int:
    """执行外部命令。Windows 下自动解析 .cmd/.bat/.exe 完整路径，
    避免 CreateProcess 找不到无后缀命令的问题"""
    exe = shutil.which(cmd[0])
    if exe is None:
        print(f"[错误] 找不到命令: {cmd[0]}，请确认已安装并配置 PATH")
        return 127
    resolved = [exe, *cmd[1:]]
    print(f"\n{'=' * 60}\n$ {' '.join(resolved)}\n{'=' * 60}")
    return subprocess.call(resolved)


def clean_results():
    """清空上一次的结果目录，防止新旧 json 混杂导致报告包含旧数据"""
    if RESULTS_DIR.exists():
        shutil.rmtree(RESULTS_DIR)
        print(f"[清理] 已删除旧结果目录: {RESULTS_DIR}")


def print_summary(results_dir: Path):
    """统计 results 里的测试结果，终端直接输出摘要（不用开浏览器先看个大概）"""
    total = passed = failed = broken = skipped = 0
    for f in results_dir.glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        # 只统计用例结果文件（有 outcome 字段；environment.properties 等非用例文件无 outcome）
        outcome = d.get("outcome")
        if outcome is None:
            continue
        total += 1
        if outcome == "passed":
            passed += 1
        elif outcome == "failed":
            failed += 1
        elif outcome == "broken":
            broken += 1
        elif outcome == "skipped":
            skipped += 1

    print(f"\n{'=' * 60}")
    print(f"测试完成: 共 {total} | ✅ 通过 {passed} | ❌ 失败 {failed} "
          f"| 💥 异常 {broken} | ⏭ 跳过 {skipped}")
    if failed or broken:
        print("有失败用例，请在 allure 报告中查看详情")
    print(f"{'=' * 60}")


def validate_config():
    """启动前校验 pytest.ini 的 testpaths 是否指向存在的目录，
    提前给出友好报错，避免 pytest 收集 0 条用例后才发现路径错了"""
    import configparser

    ini_path = BASE_DIR / "pytest.ini"
    if not ini_path.exists():
        return  # 没有 ini 时交给 pytest 自己处理默认行为

    cfg = configparser.ConfigParser()
    cfg.read(ini_path, encoding="utf-8")
    testpaths = cfg.get("pytest", "testpaths", fallback=None)
    if testpaths:
        for p in testpaths.split():
            if not (BASE_DIR / p).exists():
                print(f"[错误] pytest.ini 的 testpaths 指向不存在的目录: {p}")
                sys.exit(2)


def main():
    setup_logging(console_on=False)

    # ⓪ 校验 pytest.ini 配置
    validate_config()

    # ① 清理旧结果
    clean_results()

    # ② 跑 pytest（透传命令行参数；不传参数时 pytest 读 ini 的 testpaths）
    pytest_args = sys.argv[1:]
    code = run([
        sys.executable, "-m", "pytest",
        *pytest_args,
        f"--alluredir={RESULTS_DIR}",
        "-v", "--tb=short",
    ])

    # ③ 用例收集失败（参数错误/路径不存在/导入错误）时结果目录不存在，直接退出
    if not RESULTS_DIR.exists() or not any(RESULTS_DIR.iterdir()):
        print(f"\n[错误] 未产生测试结果，pytest 退出码: {code}")
        print("请检查测试路径/参数是否正确: python run.py <pytest参数>")
        sys.exit(code)

    # ④ 终端输出通过率摘要
    print_summary(RESULTS_DIR)

    # ⑤ 检查 allure 命令是否可用
    if shutil.which("allure") is None:
        print("[警告] 未找到 allure 命令，无法生成报告")
        print(f"结果 json 已保存到: {RESULTS_DIR}")
        print("请安装 allure 并配置 PATH 后手动执行:")
        print(f"    allure generate {RESULTS_DIR} -o {REPORT_DIR} --clean")
        sys.exit(0)

    # ⑥ 生成 allure 静态报告（--clean 覆盖旧报告）
    code = run(["allure", "generate", str(RESULTS_DIR), "-o", str(REPORT_DIR), "--clean"])
    if code != 0:
        sys.exit(code)

    # ⑦ CI 环境只生成报告不启动服务（allure open 是常驻进程，会挂住流水线）
    if "--ci" in sys.argv:
        print(f"\n[完成] 报告已生成: {REPORT_DIR}")
    else:
        run(["allure", "open", str(REPORT_DIR)])


if __name__ == "__main__":
    print(f"[diag] 服务端 data_dir = {get_settings().data_dir}")
    main()
