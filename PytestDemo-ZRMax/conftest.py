from pathlib import Path
from common.data_helper import data
import logging
from common.logger import setup_logging,set_console


setup_logging()
logger = logging.getLogger(__name__)
# 设置 root logger
BASE_PATH = Path(__file__).resolve().parent
config = data.load_ini(BASE_PATH / "pytest.ini")
console_on = config.getboolean("pytest", "log_cli", fallback=True)
set_console(console_on)
logger.info("========== 测试开始 ==========")