import allure
import pytest

from common.data_helper import data
from pathlib import Path
from common.case_runner import run_case

TESTDATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "test_item.yaml"
DELETE_ITEM_DATA = data.load_yaml(TESTDATA_PATH)["delete_item"]


@allure.feature("条目模块")
@allure.story("删除条目功能")
class TestItemQuery(object):

    @pytest.mark.usefixtures("data_backup")
    @pytest.mark.parametrize("cases", DELETE_ITEM_DATA["cases"])
    def test_query_item_by_id(self, cases, auth_client):
        run_case(auth_client, DELETE_ITEM_DATA, cases)
