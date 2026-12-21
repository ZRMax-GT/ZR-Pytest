
import shutil
import json
import zipfile
from pathlib import Path


class DataSnapshot:
    """数据快照：测试前备份 JSON 元信息 + 文件实体目录，teardown 时还原"""

    def __init__(self, file_paths: list, dirs: list = None):
        """
        :param file_paths: 要管理的 json 数据文件路径列表
        :param dirs: 要管理的实体目录列表（如服务端 data/files），整目录打包备份
        """
        self.file_paths = [Path(p) for p in file_paths if p and p.strip()]  # 过滤空串
        self.dirs = [Path(d) for d in (dirs or []) if d and d.strip()]
        # 备份文件放在同级 backup 目录下
        self.backup_dir = self.file_paths[0].parent / "backup"

    def _read_json(self, path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def snapshot(self):
        """备份当前数据（setup 阶段调用）"""
        self.backup_dir.mkdir(exist_ok=True)
        for f in self.file_paths:
            if not f.is_file():  # 目录/不存在的路径直接跳过并报警
                print(f"[snapshot] 警告: {f} 不是文件，跳过")
                continue
            shutil.copy2(f, self.backup_dir / f.name)
        for d in self.dirs:
            if d.exists():
                shutil.make_archive(str(self.backup_dir / f"{d.name}_dir"), "zip", d)
        total = len(self.file_paths) + sum(1 for d in self.dirs if d.exists())
        print(f"[snapshot] 已备份 {total} 项 (含实体目录) -> {self.backup_dir}")

    def restore(self):
        """还原数据（teardown 阶段调用）"""
        for f in self.file_paths:
            backup = self.backup_dir / f.name
            if backup.exists():
                shutil.copy2(backup, f)
                print(f"[restore] {f.name} 已还原")
            else:
                print(f"[restore] 警告: {f.name} 没有备份，跳过")
        for d in self.dirs:
            backup_zip = self.backup_dir / f"{d.name}_dir.zip"
            if not backup_zip.exists():
                print(f"[restore] 警告: {d.name} 没有备份，跳过")
                continue
            # 清空目录再解压回去（删除测试期间新增/修改的实体）
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir(parents=True, exist_ok=True)
            shutil.unpack_archive(str(backup_zip), d)
            print(f"[restore] 实体目录 {d.name} 已还原")

    # 上下文管理器支持
    def __enter__(self):
        self.snapshot()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.restore()
        return False


if __name__ == "__main__":
    import requests
    with DataSnapshot(
        file_paths=[
            r"D:\DTools\PythonWorkSpaces\FastAPIProject\data\items.json",
            r"D:\DTools\PythonWorkSpaces\FastAPIProject\data\files.json",
        ],
        dirs=[r"D:\DTools\PythonWorkSpaces\FastAPIProject\data\files"],
    ):
        resp = requests.post("http://127.0.0.1:8000/api/auth/login",
                             json={"username": "admin", "password": "admin123"})
        token = resp.json()["access_token"]
        requests.post("http://127.0.0.1:8000/items",
                      headers={"Authorization": f"Bearer {token}"},
                      json={"name": "临时数据", "price": 1})
        print("测试操作完成")
    print("数据已还原")
