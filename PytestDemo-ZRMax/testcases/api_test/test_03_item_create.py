import allure
import pytest

from pathlib import Path
from common.data_helper import data
from common.case_runner import run_case



TESTDATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "test_item.yaml"
ITEM_DATA = data.load_yaml(TESTDATA_PATH)
CREATE_ITEM_DATA = ITEM_DATA["create_item"]
CREATE_ITEMS_DATA = ITEM_DATA["create_items"]



@allure.feature("条目模块")
@allure.story("创建条目功能")
class TestItemCreate(object):

    @pytest.mark.smoke
    @pytest.mark.usefixtures("data_backup")
    @pytest.mark.parametrize("cases", CREATE_ITEM_DATA["cases"])
    def test_create_item(self, cases, auth_client):
        run_case(auth_client, CREATE_ITEM_DATA, cases)


    # @pytest.mark.skip
    @pytest.mark.usefixtures("data_backup")
    @pytest.mark.parametrize("cases", CREATE_ITEMS_DATA["cases"])
    def test_create_items(self, cases, auth_client):
        run_case(auth_client, CREATE_ITEMS_DATA, cases)



