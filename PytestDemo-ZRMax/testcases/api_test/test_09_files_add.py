import allure
import pytest

from pathlib import Path
from common.data_helper import data
from common.case_runner import run_case



TESTDATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "test_file.yaml"
ITEM_DATA = data.load_yaml(TESTDATA_PATH)
ADD_FILE_DATA = ITEM_DATA["add_file"]




@allure.feature("文件模块")
@allure.story("上传文件功能")
class TestFileAdd(object):

    @pytest.mark.smoke
    @pytest.mark.usefixtures("data_backup")
    @pytest.mark.parametrize("cases", ADD_FILE_DATA["cases"])
    def test_add_file(self, cases, auth_client):
        run_case(auth_client, ADD_FILE_DATA, cases)





