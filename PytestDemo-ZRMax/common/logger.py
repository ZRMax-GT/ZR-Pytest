import logging
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

# 根目录路径
BASE_PATH = Path(__file__).resolve().parent.parent
LOG_PATH = BASE_PATH / "logs"
LOG_PATH.mkdir(parents=True, exist_ok=True)

FORMATTER = "%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d | %(message)s"


_LEVELS = {"debug": logging.DEBUG, "info": logging.INFO, "warning": logging.WARNING,
           "error": logging.ERROR, "critical": logging.CRITICAL}

# LEVEL = _LEVELS.get(str(setting.get("loglevel", "info")).lower(), logging.INFO)


def setup_logging(level=logging.DEBUG, console_on: bool = True):
    """
    在 conftest.py 中调用一次，配置 root logger。
    所有模块中 logging.getLogger(__name__) 的子 logger 会自动继承：
    级别、handler、输出格式。
    幂等：重复调用不会重复添加 handler。
    """
    root = logging.getLogger()

    # 已配置过就跳过（防止 pytest 重复收集/多次 import 导致重复输出）
    if getattr(root, "_configured", False):
        return

    root.setLevel(level)
    formatter = logging.Formatter(FORMATTER)

    # 文件管道：按天命名，5MB 轮转保留 3 份
    log_file = LOG_PATH / f"{time.strftime('%Y-%m-%d')}.log"
    fh = RotatingFileHandler(log_file, mode="a",
                             maxBytes=5 * 1024 * 1024,
                             backupCount=3, encoding="UTF-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(formatter)
    root.addHandler(fh)

    # 控制台管道
    if console_on:
        ch = logging.StreamHandler()
        ch.setLevel(logging.DEBUG)
        ch.setFormatter(formatter)
        root.addHandler(ch)

    setattr(root, "_configured", True)


def set_console(on: bool):
    """运行中开/关控制台输出（操作 root logger）"""
    root = logging.getLogger()
    is_console = lambda h: isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler)

    if on:
        if not any(is_console(h) for h in root.handlers):
            ch = logging.StreamHandler()
            ch.setLevel(logging.DEBUG)
            ch.setFormatter(logging.Formatter(FORMATTER))
            root.addHandler(ch)
    else:
        for h in root.handlers[:]:
            if is_console(h):
                root.removeHandler(h)
