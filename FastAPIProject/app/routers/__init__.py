"""路由集合：health / auth / items / files。"""

from app.routers import auth, files, health, items

__all__ = ["auth", "files", "health", "items"]
