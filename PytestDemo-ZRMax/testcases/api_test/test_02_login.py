import allure
import pytest
from pathlib import Path
from common.data_helper import data
from common.case_runner import run_case


TESTDATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "test_user.yaml"
LOGIN_DATA = data.load_yaml(TESTDATA_PATH)["login"]



@allure.feature("登录模块")
@allure.story("登录功能")
class TestUserLogin(object):

    @pytest.mark.smoke
    @pytest.mark.parametrize("cases", LOGIN_DATA["cases"])
    def test_login(self, cases, auth_client):
        run_case(auth_client, LOGIN_DATA, cases)
