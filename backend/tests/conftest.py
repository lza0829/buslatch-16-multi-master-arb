"""pytest 全局夹具：把数据库隔离到临时目录，且必须在 app.db 导入前设置。"""
import os
import tempfile
from pathlib import Path

_测试数据目录 = Path(tempfile.mkdtemp(prefix="buslatch-pytest-"))
os.environ.setdefault("数据目录", str(_测试数据目录))
# 预置目录指向仓库 fixtures（夹具箱子由测试按相对路径直接读取，此变量仅为完整）
os.environ.setdefault("预置目录", str(Path(__file__).resolve().parents[2] / "fixtures"))
