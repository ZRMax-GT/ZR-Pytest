import allure
import pytest

from pathlib import Path
from common.data_helper import data
from common.case_runner import run_case


TESTDATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "test_item.yaml"
GET_ITEM_DATA = data.load_yaml(TESTDATA_PATH)["get_item"]



@allure.feature("条目模块")
@allure.story("查询条目功能")
class TestItemQuery(object):

    @pytest.mark.smoke
    @pytest.mark.parametrize("cases", GET_ITEM_DATA["cases"])
    def test_query_item_by_id(self, cases, auth_client):
        run_case(auth_client,GET_ITEM_DATA, cases)





