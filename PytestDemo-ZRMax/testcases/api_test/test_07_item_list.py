import allure
import pytest

from common.data_helper import data
from pathlib import Path
from common.case_runner import run_case

TESTDATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "test_item.yaml"
ITEM_DATA = data.load_yaml(TESTDATA_PATH)
LIST_ITEM_DATA = ITEM_DATA["list_item"]
CATEGORIES_ITEM_DATA = ITEM_DATA["categories_item"]


@allure.feature("条目模块")
@allure.story("列表分页功能")
class TestItemList(object):

    @pytest.mark.parametrize("cases", LIST_ITEM_DATA["cases"])
    def test_list_item(self, cases, auth_client):
        run_case(auth_client, LIST_ITEM_DATA, cases)


    # 这个测试用例的数据还得挖边界
    @pytest.mark.parametrize("cases", CATEGORIES_ITEM_DATA["cases"])
    def test_list_categories_item(self, cases, auth_client):
        run_case(auth_client, CATEGORIES_ITEM_DATA, cases)


