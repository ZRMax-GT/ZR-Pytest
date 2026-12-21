import pytest


from common.case_runner import run_case



class TestService(object):


    @pytest.mark.smoke
    def test_service_health(self, client):
        run_case(client,{"path":"/api/health","method":"GET"},{
            "case_id":"Service001",
            "title":"检查服务是否存活",
            "severity": "critical",
            "request":{},
            "expected":{
                "status_code":200,
                "json_fields":{
                    "status":"ok",
                    "app":"FastAPI 练习项目"
                }
            }
        })
