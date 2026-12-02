"""多主仲裁账 · 同票胜出臂验收测试。

所有对撞均为**真实线程**（threading.Thread + Barrier，每线程独立 DB 连接 /
独立 HTTP 客户端），禁止单线程连调两次假装争线。
"""
from __future__ import annotations

import inspect
import json
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from app.db import 连接
from app.main import app
from app.modules import 多主仲裁账 as A

仓库根 = Path(__file__).resolve().parents[2]
胜出箱 = 仓库根 / "fixtures" / "胜出同票箱"
缺口箱 = 仓库根 / "fixtures" / "争线缺口箱"

双主键 = A.仲裁总线双主
对照键 = A.仲裁总线对照
服务端口 = 12499
基础地址 = f"http://127.0.0.1:{服务端口}"


# ---------------------------------------------------------------------------
# 夹具
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def 服务器():
    """在守护线程里起真实 uvicorn，HTTP 真双线程打它。"""
    config = uvicorn.Config(app, host="127.0.0.1", port=服务端口, log_level="error")
    server = uvicorn.Server(config)
    线程 = threading.Thread(target=server.run, name="pytest-uvicorn-仲裁", daemon=True)
    线程.start()
    健康 = False
    for _ in range(120):
        try:
            r = httpx.get(f"{基础地址}/健康", timeout=1.0)
            if r.status_code == 200:
                健康 = True
                break
        except Exception:
            time.sleep(0.1)
    assert 健康, "uvicorn 测试服务器未就绪"
    yield 基础地址
    server.should_exit = True
    线程.join(timeout=8)


@pytest.fixture()
def 复位(服务器):
    r = httpx.post(f"{服务器}/仲裁湾/复位", timeout=20)
    assert r.status_code == 200, r.text
    return 服务器


def _json(r: httpx.Response):
    try:
        return r.json()
    except Exception:
        return {}


def _http真双争(base: str, 键: str, 主A: str, 主B: str,
               路径: str = "/仲裁湾/争线", 额外: dict | None = None):
    """两个真线程 + Barrier 同发 HTTP 争线，返回双方回包。"""
    屏障 = threading.Barrier(2)
    行: list[dict] = []
    锁 = threading.Lock()

    def 打(主号: str):
        try:
            with httpx.Client(base_url=base, timeout=25) as cli:
                屏障.wait(timeout=15)
                body = {"总线键": 键, "主号": 主号}
                if 额外:
                    body.update(额外)
                r = cli.post(路径, json=body)
                with 锁:
                    行.append({"主号": 主号, "码": r.status_code,
                               "json": _json(r), "text": r.text})
        except Exception as e:  # 真线程异常必须显式失败，不许静默
            with 锁:
                行.append({"主号": 主号, "码": -1, "err": repr(e)})

    ts = [threading.Thread(target=打, args=(m,), name=f"http争线-{m}")
          for m in (主A, 主B)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=40)
    assert not any(t.is_alive() for t in ts), "HTTP 对撞线程超时未结束"
    assert len(行) == 2, f"对撞只回来 {len(行)} 条"
    return 行


def _模块真双争(键: str, 主A: str, 主B: str):
    """模块级真双线程：各自 sqlite 连接，Barrier 同发。"""
    屏障 = threading.Barrier(2)
    行: list[dict] = []
    锁 = threading.Lock()

    def 打(主号: str):
        c = 连接()
        try:
            屏障.wait(timeout=15)
            try:
                r = A.争线(c, 总线键=键, 主号=主号)
                with 锁:
                    行.append({"主号": 主号, "胜出": True, "结果": r})
            except A.仲裁异常 as e:
                with 锁:
                    行.append({"主号": 主号, "胜出": False, "文案": str(e),
                               "错码": e.错码})
        finally:
            c.close()

    ts = [threading.Thread(target=打, args=(m,), name=f"模块争线-{m}")
          for m in (主A, 主B)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=40)
    assert not any(t.is_alive() for t in ts)
    return 行


def _核证(base: str, 键: str) -> dict:
    r = httpx.get(f"{base}/仲裁湾/核证", params={"总线键": 键}, timeout=10)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------------------
# 0. 夹具分放
# ---------------------------------------------------------------------------

def test_夹具分放胜出同票箱与争线缺口箱():
    正例 = json.loads((胜出箱 / "单主占线.json").read_text(encoding="utf-8"))
    对撞 = json.loads((胜出箱 / "真双线程同票对撞.json").read_text(encoding="utf-8"))
    抹证 = json.loads((缺口箱 / "抹证后再双争.json").read_text(encoding="utf-8"))
    清态 = json.loads((缺口箱 / "清态一次.json").read_text(encoding="utf-8"))
    半截 = json.loads((缺口箱 / "半截回滚拉起.json").read_text(encoding="utf-8"))
    assert 正例["箱"] == "胜出同票箱"
    assert 对撞["架构臂"] == "同票胜出臂"
    assert 抹证["架构收口"] == "同票胜出臂-抹证整拒"
    assert {p.name for p in 胜出箱.glob("*.json")} >= {"单主占线.json", "真双线程同票对撞.json"}
    assert {p.name for p in 缺口箱.glob("*.json")} >= {
        "抹证后再双争.json", "清态一次.json", "半截回滚拉起.json"}
    # 夹具总线键必须与代码常量同一
    assert 对撞["总线键"] == 双主键 == 抹证["总线键"]
    assert 正例["总线键"] == 对照键 == 清态["总线键"] == 半截["总线键"]


# ---------------------------------------------------------------------------
# 1. 正例：单主占线，对照册长度恒一
# ---------------------------------------------------------------------------

def test_正例单主占线_对照册长度一(复位):
    r = httpx.post(f"{复位}/仲裁湾/单主对照", json={"主号": "单主-对照01"}, timeout=10)
    assert r.status_code == 200, r.text
    win = r.json()
    assert win["胜出"] is True
    assert win["胜出进程号"] == "单主-对照01"  # 徽章键名=胜出进程号

    册 = httpx.get(f"{复位}/仲裁湾/对照册", timeout=10).json()
    assert 册["有效胜出数"] == 1
    assert len(册["有效胜出"]) == 1  # 单主对照册长度同样为一
    assert 册["有效胜出"][0]["胜出进程号"] == "单主-对照01"
    assert 册["证据有无"] is True and 册["核对位"] is True

    租约 = httpx.get(f"{复位}/租约簿", timeout=10).json()
    有效 = [x for x in 租约 if x["总线键"] == 对照键 and x["态"] == "有效"]
    assert len(有效) == 1
    assert 有效[0]["租约号"] == win["租约号"]

    会话 = httpx.get(f"{复位}/会话廊", timeout=10).json()
    开 = [x for x in 会话 if x["总线键"] == 对照键 and x["态"] == "开"]
    assert len(开) == 1 and 开[0]["租约号"] == win["租约号"]


# ---------------------------------------------------------------------------
# 2. 真双线程对撞（模块级，直接打仲裁函数）
# ---------------------------------------------------------------------------

def test_模块级真双线程对撞_有效胜出恒一(服务器):
    c = 连接()
    A.全复位(c)
    c.close()

    行 = _模块真双争(双主键, "模块主甲-01", "模块主乙-02")
    胜 = [x for x in 行 if x["胜出"]]
    败 = [x for x in 行 if not x["胜出"]]
    assert len(行) == 2
    assert len(胜) == 1 and len(败) == 1  # 一胜一败，失败闭到单胜出
    assert 败[0]["错码"] == A.错码_双主胜出
    assert A.落败短语 in 败[0]["文案"] and A.错码_双主胜出 in 败[0]["文案"]

    c = 连接()
    核 = A.核证按总线(c, 双主键)
    c.close()
    assert len(核["有效胜出"]) == 1  # 断言有效胜出长度恒一
    assert 核["有效胜出数"] == 1 and 核["有效胜出水位"] == 1
    assert 核["有效胜出"][0]["胜出进程号"] == 胜[0]["结果"]["胜出进程号"]
    assert 核["核对位"] is True and 核["证据有无"] is True


# ---------------------------------------------------------------------------
# 3. 真双线程 HTTP 对撞：败方回包固定文案 + 冲突账落行 + 刷新可复现
# ---------------------------------------------------------------------------

def test_HTTP真双线程对撞_败方文案与冲突行(复位):
    行 = _http真双争(复位, 双主键, "HTTP主甲-01", "HTTP主乙-02")
    码集 = sorted(x["码"] for x in 行)
    assert 码集 == [200, 409], 行
    胜行 = next(x for x in 行 if x["码"] == 200)
    败行 = next(x for x in 行 if x["码"] == 409)
    胜体 = 胜行["json"]
    败详情 = 败行["json"].get("detail", "")
    assert A.落败短语 in 败详情          # 败方回包固定争线落败文案
    assert A.错码_双主胜出 in 败详情
    assert 双主键 in 败详情

    核 = _核证(复位, 双主键)
    assert len(核["有效胜出"]) == 1
    assert 核["有效胜出"][0]["胜出进程号"] == 胜体["胜出进程号"]
    assert 核["胜出摘要"]

    # 败方必须落冲突账，且带固定文案与败方主号
    冲突 = httpx.get(f"{复位}/冲突账", timeout=10).json()
    本行 = [r for r in 冲突 if r["总线键"] == 双主键
            and r.get("败方主号") in ("HTTP主甲-01", "HTTP主乙-02")
            and r["错码"] == A.错码_双主胜出]
    assert len(本行) == 1
    assert A.落败短语 in (本行[0].get("落败文案") or "")
    assert 本行[0]["胜出租约"] == 胜体["租约号"]

    # 争线页刷新（全新 GET，无任何本地状态）后败方空手仍可复现
    盘面 = httpx.get(f"{复位}/仲裁湾/盘面", params={"总线键": 双主键}, timeout=10).json()
    assert 盘面["核证"]["有效胜出"][0]["胜出进程号"] == 胜体["胜出进程号"]  # 徽章同源
    assert len(盘面["败方空手"]) == 1
    assert 盘面["败方空手"][0]["租约号"] == ""
    败空手 = 盘面["败方空手"][0]
    assert 败空手["会话号"] == 本行[0]["败方会话"]


def test_对撞端点内部确为服务端真双线程(复位):
    r = httpx.post(f"{复位}/仲裁湾/对撞", json={
        "总线键": 双主键, "主号A": "湾甲-01", "主号B": "湾乙-02"}, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["真线程"] is True
    assert len(set(d["线程号表"])) == 2  # 两个不同 OS 线程
    assert d["胜出数"] == 1 and d["败方数"] == 1
    assert len(d["有效胜出"]) == 1
    assert A.落败短语 in d["败方文案"]
    码 = sorted(x["回包"] for x in d["对撞"])
    assert 码 == [200, 409]


# ---------------------------------------------------------------------------
# 4. 负例：抹证后再真双争 —— 同票臂整拒，长度恒一，败方落冲突行
# ---------------------------------------------------------------------------

def test_抹证后再真双争_同票臂收口(复位):
    # 先产生唯一胜出（对撞端点本身即服务端真双线程）
    c0 = httpx.post(f"{复位}/仲裁湾/对撞", json={
        "总线键": 双主键, "主号A": "抹证前-甲", "主号B": "抹证前-乙"}, timeout=30).json()
    胜主 = c0["有效胜出"][0]["胜出进程号"]
    胜租 = c0["有效胜出"][0]["胜出租约"]
    assert len(c0["有效胜出"]) == 1

    # 抹证：删证据，不动裁决钉 / 租约
    m = httpx.post(f"{复位}/仲裁湾/抹证", json={"总线键": 双主键}, timeout=10)
    assert m.status_code == 200, m.text
    mj = m.json()
    assert mj["证据有无"] is False
    assert mj["有效胜出数"] == 1          # 水位不因抹证变两/变零
    assert mj["核对位"] is False           # 证据缺口 → 核证红

    核抹 = _核证(复位, 双主键)
    assert 核抹["证据有无"] is False
    assert 核抹["核对位"] is False
    assert len(核抹["有效胜出"]) == 1
    assert 核抹["有效胜出"][0]["胜出租约"] == 胜租
    assert any("证据缺失" in p for p in 核抹["问题"])

    # 抹证后再双争：必须真双线程，不得连点冒充
    行 = _http真双争(复位, 双主键, "抹证后-丙", "抹证后-丁")
    assert sorted(x["码"] for x in 行) == [409, 409]  # 整拒
    for x in 行:
        detail = x["json"].get("detail", "")
        assert A.落败短语 in detail and A.错码_双主胜出 in detail
        assert "整拒" in detail or "抹除" in detail

    # 收口断言：有效胜出长度恒一
    核后 = _核证(复位, 双主键)
    assert len(核后["有效胜出"]) == 1
    assert 核后["有效胜出数"] == 1 == 核后["有效胜出水位"]
    assert 核后["有效胜出"][0]["胜出进程号"] == 胜主  # 原胜出不被顶替、不变两

    # 败方落冲突行（两个新败方主号各一行）
    冲突 = httpx.get(f"{复位}/冲突账", timeout=10).json()
    新败 = [r for r in 冲突 if r["总线键"] == 双主键
            and r.get("败方主号") in ("抹证后-丙", "抹证后-丁")]
    assert len(新败) == 2
    assert all(r["错码"] == A.错码_双主胜出 for r in 新败)
    assert all(A.落败短语 in (r.get("落败文案") or "") for r in 新败)

    # 租约簿里该总线仍只有一条有效租约
    租约 = httpx.get(f"{复位}/租约簿", timeout=10).json()
    有效 = [x for x in 租约 if x["总线键"] == 双主键 and x["态"] == "有效"]
    assert len(有效) == 1 and 有效[0]["租约号"] == 胜租

    # 总线验同屏：仲裁核对位红 + 双主胜出错码仍在载荷里
    验 = httpx.get(f"{复位}/总线验", timeout=10).json()
    assert 验["仲裁错码"] == A.错码_双主胜出
    assert 验["仲裁核对位"] is False
    assert 验["核对位"] is False
    assert any("证据缺失" in p for p in 验["仲裁问题"])


# ---------------------------------------------------------------------------
# 5. 清态一次性：首写成功，二次必须失败
# ---------------------------------------------------------------------------

def test_清态写一次后二次清态必须失败(复位):
    r1 = httpx.post(f"{复位}/仲裁湾/清态", json={"总线键": 对照键}, timeout=10)
    assert r1.status_code == 200, r1.text
    assert r1.json()["态"] == "待争"
    r2 = httpx.post(f"{复位}/仲裁湾/清态", json={"总线键": 对照键}, timeout=10)
    assert r2.status_code == 409
    assert A.清态短语 in r2.json()["detail"]

    # 模块级同样失败闭
    c = 连接()
    try:
        with pytest.raises(A.仲裁异常) as ei:
            A.清态(c, 对照键)
        assert A.清态短语 in str(ei.value)
        assert ei.value.错码 == A.错码_清态二次
    finally:
        c.close()

    # 清态表每总线至多一行（唯一约束兜底）
    c = 连接()
    n = c.execute("SELECT COUNT(*) FROM 仲裁清态 WHERE 总线键=?", (对照键,)).fetchone()[0]
    c.close()
    assert n == 1


# ---------------------------------------------------------------------------
# 6. 半截胜出证未提交 → 回滚 / 拉起后仍待争
# ---------------------------------------------------------------------------

def test_半截胜出回滚后拉起仍待争(服务器):
    c = 连接()
    A.全复位(c)
    c.close()

    c = 连接()
    半成品 = A.半截胜出未提交(c, 对照键, "半截主-9")
    c.close()  # 事务已在 helper 内 ROLLBACK；关连接模拟进程退出

    # 新开连接 = 拉起
    c2 = 连接()
    try:
        bay = A._取湾(c2, 对照键)
        assert bay is None or bay["态"] == "待争"
        assert c2.execute("SELECT COUNT(*) FROM 仲裁证据").fetchone()[0] == 0
        assert c2.execute("SELECT COUNT(*) FROM 租约簿 WHERE 租约号=?",
                          (半成品["租约号"],)).fetchone()[0] == 0
        assert c2.execute("SELECT COUNT(*) FROM 会话廊 WHERE 会话号=?",
                          (半成品["会话号"],)).fetchone()[0] == 0
        bus = c2.execute("SELECT 占用态,持有租约 FROM 总线台 WHERE 总线键=?",
                         (对照键,)).fetchone()
        assert bus["占用态"] == "空闲" and bus["持有租约"] == ""
        # 拉起后仍可正常争线，且长度一
        r = A.争线(c2, 总线键=对照键, 主号="拉起后-主")
        assert r["胜出"] is True
        核 = A.核证按总线(c2, 对照键)
        assert len(核["有效胜出"]) == 1
    finally:
        c2.close()


# ---------------------------------------------------------------------------
# 7. 核证字段契约 + 同一计数源
# ---------------------------------------------------------------------------

def test_核证按总线交回四要素且计数同源(复位):
    _http真双争(复位, 双主键, "核证主甲", "核证主乙")
    v = _核证(复位, 双主键)
    for 键 in ("有效胜出数", "胜出摘要", "证据有无", "核对位"):
        assert 键 in v, f"核证缺少 {键}"
    assert v["有效胜出数"] == len(v["有效胜出"]) == v["有效胜出水位"]
    assert isinstance(v["胜出摘要"], str) and v["胜出摘要"]
    assert v["证据有无"] is True and v["核对位"] is True
    # 无争线的对照总线：零胜出也是自洽核对
    v0 = _核证(复位, 对照键)
    assert v0["有效胜出数"] == 0 and v0["核对位"] is True


# ---------------------------------------------------------------------------
# 8. 四线程同时对撞（加严）：仍只一胜，余者全部落败
# ---------------------------------------------------------------------------

def test_四线程对撞仍只有一条胜出租约(服务器):
    c = 连接()
    A.全复位(c)
    c.close()
    屏障 = threading.Barrier(4)
    行 = []
    锁 = threading.Lock()

    def 打(i: int):
        cc = 连接()
        try:
            屏障.wait(timeout=15)
            try:
                r = A.争线(cc, 总线键=双主键, 主号=f"四主-{i}")
                with 锁:
                    行.append(("胜", r["胜出进程号"]))
            except A.仲裁异常 as e:
                with 锁:
                    行.append(("败", str(e)))
        finally:
            cc.close()

    ts = [threading.Thread(target=打, args=(i,)) for i in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(40)
    胜 = [x for x in 行 if x[0] == "胜"]
    败 = [x for x in 行 if x[0] == "败"]
    assert len(行) == 4 and len(胜) == 1 and len(败) == 3
    c = 连接()
    try:
        核 = A.核证按总线(c, 双主键)
        assert len(核["有效胜出"]) == 1
        assert c.execute(
            "SELECT COUNT(*) FROM 租约簿 WHERE 总线键=? AND 态='有效'",
            (双主键,)).fetchone()[0] == 1
        assert c.execute(
            "SELECT COUNT(*) FROM 会话廊 WHERE 总线键=? AND 态='开' AND 租约号<>''",
            (双主键,)).fetchone()[0] == 1
    finally:
        c.close()


# ---------------------------------------------------------------------------
# 9. DB 硬闸：唯一索引存在且直接拒绝双有效租约
# ---------------------------------------------------------------------------

def test_数据库级双胜出硬闸存在(服务器):
    c = 连接()
    try:
        索引 = {r[0] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
        assert "唯一有效租约每总线" in 索引
        assert "唯一开会话每总线" in 索引
        A.全复位(c)
        ts = A.现在()
        c.execute("INSERT INTO 租约簿(租约号,总线键,持有会话,世代,态,开时,释时) "
                  "VALUES('租约-硬闸A',?,'会话-X',1,'有效',?,'')", (对照键, ts))
        c.commit()
        with pytest.raises(Exception):  # 同一总线第二条有效租约 → 唯一索引拒绝
            c.execute("INSERT INTO 租约簿(租约号,总线键,持有会话,世代,态,开时,释时) "
                      "VALUES('租约-硬闸B',?,'会话-Y',1,'有效',?,'')", (对照键, ts))
            c.commit()
        c.rollback()
    finally:
        c.close()


# ---------------------------------------------------------------------------
# 10. 前端互斥按钮不是锁；服务端只认同票事务
# ---------------------------------------------------------------------------

def test_前端互斥字段不参与裁决且页面声明非锁(复位):
    # 带任何“前端互斥/mutex”字样的字段都被 pydantic 忽略，裁决照常服务端收口
    r = httpx.post(f"{复位}/仲裁湾/争线", json={
        "总线键": 对照键, "主号": "按钮测试主",
        "前端互斥": True, "mutex": True, "互斥锁": "已按下",
    }, timeout=10)
    assert r.status_code == 200, r.text
    assert r.json()["胜出进程号"] == "按钮测试主"
    r2 = httpx.post(f"{复位}/仲裁湾/争线", json={
        "总线键": 对照键, "主号": "后来主", "前端互斥": False}, timeout=10)
    assert r2.status_code == 409 and A.落败短语 in r2.json()["detail"]

    # 仲裁函数签名里不存在任何客户端锁参数
    参数 = set(inspect.signature(A.争线).parameters)
    assert not any("锁" in p or "mutex" in p.lower() or "互斥" in p for p in 参数)

    # 前端争线页：对撞走后端真双线程端点，且明示互斥按钮不是锁
    页 = (仓库根 / "frontend" / "src" / "pages" / "仲裁湾.jsx").read_text(encoding="utf-8")
    assert "/仲裁湾/对撞" in 页
    assert "真双线程" in 页
    assert "不是锁" in 页 or "非锁" in 页


# ---------------------------------------------------------------------------
# 11. 既有主链测试仍与仲裁面共存（TestClient 冒烟）
# ---------------------------------------------------------------------------

def test_主链开关冲突核证与仲裁共存():
    with TestClient(app) as client:
        assert client.post("/演示/复位").status_code == 200
        r = client.post("/会话廊/开", json={"外设号": "外设闪存"})
        assert r.status_code == 200
        sid = r.json()["会话号"]
        r2 = client.post("/会话廊/开", json={"外设号": "外设闪存"})
        assert r2.status_code == 409
        assert client.post("/会话廊/关", json={"会话号": sid}).status_code == 200
        v = client.get("/总线验").json()
        assert v["核对位"] is True
        assert v["仲裁核对位"] is True
        assert v["仲裁有效胜出数"] == 0  # 主链总线不在仲裁湾裁决槽
