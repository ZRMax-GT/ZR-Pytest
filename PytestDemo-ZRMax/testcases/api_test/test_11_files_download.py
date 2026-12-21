import allure
import pytest
from pathlib import Path

from common.data_helper import data
from common.case_runner import run_case

TESTDATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "test_file.yaml"
ITEM_DATA = data.load_yaml(TESTDATA_PATH)
DOWNLOAD_FILE_DATA = ITEM_DATA["download_file"]


@allure.feature("文件模块")
@allure.story("下载文件功能")
class TestFileDownload(object):

    @pytest.mark.smoke
    @pytest.mark.usefixtures("data_backup")
    @pytest.mark.parametrize("cases", DOWNLOAD_FILE_DATA["cases"])
    def test_download_file(self, cases, auth_client, download_ctx):
        run_case(auth_client, DOWNLOAD_FILE_DATA, cases, context=download_ctx)
