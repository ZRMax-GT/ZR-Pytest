import allure
import pytest
from pathlib import Path
from common.data_helper import data
from common.case_runner import run_case

TESTDATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "test_user.yaml"
REGISTER_DATA = data.load_yaml(TESTDATA_PATH)["register"]



@allure.feature("用户模块")
@allure.story("注册功能")
class TestUserRegister:

    @pytest.mark.smoke
    @pytest.mark.usefixtures("data_backup")
    @pytest.mark.parametrize("cases", REGISTER_DATA["cases"])
    def test_register_user(self, cases,auth_client):
        run_case(auth_client, REGISTER_DATA, cases)



