import allure
import pytest

from pathlib import Path
from common.data_helper import data
from common.case_runner import run_case



TESTDATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "test_file.yaml"
ITEM_DATA = data.load_yaml(TESTDATA_PATH)
GET_FILE_DATA = ITEM_DATA["get_file"]




@allure.feature("文件模块")
@allure.story("获取已上传文件功能")
class TestFileGet(object):


    @pytest.mark.parametrize("cases", GET_FILE_DATA["cases"])
    def test_get_file(self, cases, auth_client):
        run_case(auth_client, GET_FILE_DATA, cases)





