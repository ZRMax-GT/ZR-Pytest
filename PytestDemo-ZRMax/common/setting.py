
from pathlib import Path
from common.data_helper import data

BASE_DIR = Path(__file__).resolve().parent.parent      # 项目根
_CONFIG_PATH = BASE_DIR / "config" / "setting.ini"



setting = data.load_ini(_CONFIG_PATH).get("host","loglevel")
