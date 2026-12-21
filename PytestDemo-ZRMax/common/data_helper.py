import functools
import yaml
import json
import copy
import logging
from configparser import ConfigParser

logger = logging.getLogger(__name__)


class MyConfigParser(ConfigParser):
    """重写 optionxform，解决 .ini 文件中键名自动转小写的问题"""
    def __init__(self, defaults=None):
        ConfigParser.__init__(self, defaults=defaults)

    def optionxform(self, optionstr):
        return optionstr


class ReadFileData:
    def __init__(self):
        pass

    # ---------- 缓存核心：每个文件路径整个进程只读一次 ----------
    @staticmethod
    @functools.lru_cache(maxsize=None)
    def _load_yaml_cached(file_path: str):
        logger.info(f"[cache miss] 加载 {file_path} ......")
        with open(file_path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        logger.info(f"加载成功, 顶层键: {list(data.keys()) if isinstance(data, dict) else type(data).__name__}")
        return data

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def _load_json_cached(file_path: str):
        logger.info(f"[cache miss] 加载 {file_path} ......")
        with open(file_path, encoding="utf-8") as f:
            data = json.load(f)
        logger.info(f"加载成功, 顶层键: {list(data.keys()) if isinstance(data, dict) else type(data).__name__}")
        return data

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def _load_ini_cached(file_path: str):
        logger.info(f"[cache miss] 加载 {file_path} ......")
        config = MyConfigParser()
        config.read(file_path, encoding="UTF-8")
        return config

    # ---------- 对外接口：返回深拷贝，防止调用方污染缓存 ----------
    def load_yaml(self, file_path):
        return copy.deepcopy(self._load_yaml_cached(str(file_path)))

    def load_json(self, file_path):
        return copy.deepcopy(self._load_json_cached(str(file_path)))

    def load_ini(self, file_path):
        return self._load_ini_cached(str(file_path))


data = ReadFileData()


if __name__ == '__main__':
    print("===== yaml =====")
    print(data.load_yaml("TEMP_TEST_DATA/config.yaml"))
    print("===== json =====")
    print(data.load_json("TEMP_TEST_DATA/config.json"))
    print("===== ini =====")
    print(data.load_ini("TEMP_TEST_DATA/config.ini"))
