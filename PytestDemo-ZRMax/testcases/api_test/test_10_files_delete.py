import allure
import pytest

from pathlib import Path
from common.data_helper import data
from common.case_runner import run_case



TESTDATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "test_file.yaml"
ITEM_DATA = data.load_yaml(TESTDATA_PATH)
DELETE_FILE_DATA = ITEM_DATA["delete_file"]




@allure.feature("文件模块")
@allure.story("删除文件功能")
class TestFileDelete(object):

    @pytest.mark.usefixtures("data_backup")
    @pytest.mark.parametrize("cases", DELETE_FILE_DATA["cases"])
    def test_delete_file(self, cases, auth_client):
        run_case(auth_client, DELETE_FILE_DATA, cases)





