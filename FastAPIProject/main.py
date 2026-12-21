"""启动入口，保留 IDEA 默认的运行配置可用：

    python -m uvicorn main:app --reload
或：
    python -m uvicorn app.main:create_app --factory --reload
"""

from app.main import create_app

app = create_app()
