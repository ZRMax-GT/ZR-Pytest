import allure
import pytest

from common.data_helper import data
from pathlib import Path
from common.case_runner import run_case

TESTDATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "test_item.yaml"
UPDATE_ITEM_DATA = data.load_yaml(TESTDATA_PATH)
UPDATE_BY_PUT = UPDATE_ITEM_DATA["update_item_put"]
UPDATE_BY_PATCH = UPDATE_ITEM_DATA["update_by_patch"]

@allure.feature("条目模块")
@allure.story("修改条目功能")

class TestItemUpdate(object):
    """
    条目模块修改接口测试, 包含全量和非全量修改接口测试
    """

    @pytest.mark.smoke
    @pytest.mark.usefixtures("data_backup")
    @pytest.mark.parametrize("cases", UPDATE_BY_PUT["cases"])
    def test_update_item_put(self, cases, auth_client):
        """
            测试全量修改接口
            1. 首先备份数据, 确保数据不被污染
            2. fixture 读取数据生成测试列表
            3. setup 为用例实例化一个请求基座 auth_client
        """
        run_case(auth_client, UPDATE_BY_PUT, cases)

    @pytest.mark.smoke
    @pytest.mark.usefixtures("data_backup")
    @pytest.mark.parametrize("cases", UPDATE_BY_PATCH["cases"])
    def test_update_item_patch(self, cases, auth_client):
        """
            测试非全量修改接口
            使用方法参考 - [测试全量修改接口]
            请求方法为 : PATCH
        """
        run_case(auth_client, UPDATE_BY_PATCH, cases)