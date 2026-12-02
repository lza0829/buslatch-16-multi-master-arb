"""多主仲裁账（空桩落地方）。

架构裁决：全局只贯彻一条可落路 —— **同票胜出臂**。

铁律
----
1. 同一总线键的争线，**争线与胜出证据同笔（同一事务）** 落库：
   租约簿有效租约 + 会话廊开会话 + 总线台占用 + 仲裁证据 + 仲裁湾裁决 + 争线票，
   要么全部提交，要么全部回滚。
2. 真双线程并发以 ``BEGIN IMMEDIATE`` 串行化写锁，事务内重读裁决槽；
   败方失败闭：落“空账会话（无租约）”+ 冲突账（错码 ``双主胜出``）+ 固定落败文案。
3. DB 层再加两道硬闸：每总线至多一条有效租约、至多一枚带租约开会话、
   每总线每轮至多一份胜出证据（UNIQUE）。双胜出在任何路径下都不可能提交。
4. 抹证（删除仲裁证据行）后，裁决钉仍在；同票臂对再争**整拒**，
   有效胜出水位恒一，证据有无 / 核对位单独切开回报。
5. 清态是一次性写：首写成功开新一轮，二次清态必须失败。
6. 半截争线未提交即回滚 / 进程拉起后，总线仍为“待争”。
7. 前端互斥按钮只是界面态，不是锁；所有裁决只认服务端同票事务。

核证的“有效胜出数 / 有效胜出水位”永远来自同一个查询 ``有效胜出列表``，
页面禁止本地加减。
"""
from __future__ import annotations

import hashlib
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from typing import Any, Iterator

from app.modules.总线外设闩 import 现在, 新号

STUB = "多主仲裁账"
模块名 = "多主仲裁账"

#: 全局唯一贯彻的架构臂
架构臂 = "同票胜出臂"

#: 双主争线的固定错码（冲突账.错码 / 回包 / 核证同屏）
错码_双主胜出 = "双主胜出"
#: 清态二次写入的错码
错码_清态二次 = "清态二次拒绝"
#: 败方回包固定文案短语（测试按子串断言，禁止改写）
落败短语 = "争线落败"
#: 清态失败固定短语
清态短语 = "清态二次拒绝"

#: 仲裁湾专属总线（夹具与前端默认键，与 fixtures/胜出同票箱 内 JSON 一致）
仲裁总线双主 = "仲裁湾:双主共线SPI"
仲裁总线对照 = "仲裁湾:单主对照SPI"

_BUS_种子 = [
    (仲裁总线双主, "仲裁湾", "双主共线SPI", "SPI-ARB"),
    (仲裁总线对照, "仲裁湾", "单主对照SPI", "SPI-CTL"),
]
_外设种子 = [
    ("仲裁主甲", "仲裁湾", 仲裁总线双主, "争线主甲", "M-A"),
    ("仲裁主乙", "仲裁湾", 仲裁总线双主, "争线主乙", "M-B"),
    ("仲裁对照主", "仲裁湾", 仲裁总线对照, "单主对照", "M-C"),
]


class 仲裁异常(Exception):
    """仲裁失败闭异常。``str(e)`` 即固定回包文案。"""

    def __init__(self, 文案: str, 错码: str = 错码_双主胜出, 详情: dict | None = None):
        super().__init__(文案)
        self.文案 = 文案
        self.错码 = 错码
        self.详情 = 详情 or {}


def 落败文案(总线键: str, 胜出进程号: str, 理由: str = "") -> str:
    """固定败方回包文案：必含 ``争线落败`` 与错码 ``双主胜出``。"""
    胜主 = 胜出进程号 or "未知主"
    尾 = f"；{理由}" if 理由 else ""
    return (
        f"{落败短语}：错码={错码_双主胜出}；总线键={总线键}；"
        f"胜出进程号={胜主}{尾}"
    )


def 清态二次文案(总线键: str, 清态号: str = "") -> str:
    号 = f"（清态号={清态号}）" if 清态号 else ""
    return f"{清态短语}：总线键={总线键}{号}，清态写一次后禁止二次清态"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS 仲裁湾 (
  总线键 TEXT PRIMARY KEY,
  轮次 INTEGER NOT NULL DEFAULT 1,
  态 TEXT NOT NULL DEFAULT '待争',
  胜出进程号 TEXT NOT NULL DEFAULT '',
  胜出租约 TEXT NOT NULL DEFAULT '',
  胜出会话 TEXT NOT NULL DEFAULT '',
  胜出摘要 TEXT NOT NULL DEFAULT '',
  证据号 TEXT NOT NULL DEFAULT '',
  裁决钉 TEXT NOT NULL DEFAULT '',
  清态号 TEXT NOT NULL DEFAULT '',
  清态时 TEXT NOT NULL DEFAULT '',
  更新时 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 仲裁证据 (
  证据号 TEXT PRIMARY KEY,
  总线键 TEXT NOT NULL,
  轮次 INTEGER NOT NULL,
  胜出进程号 TEXT NOT NULL,
  租约号 TEXT NOT NULL,
  会话号 TEXT NOT NULL,
  争线号 TEXT NOT NULL,
  证据指纹 TEXT NOT NULL DEFAULT '',
  架构臂 TEXT NOT NULL DEFAULT '同票胜出臂',
  写时 TEXT NOT NULL,
  UNIQUE(总线键, 轮次)
);
CREATE TABLE IF NOT EXISTS 争线票 (
  争线号 TEXT PRIMARY KEY,
  总线键 TEXT NOT NULL,
  主号 TEXT NOT NULL,
  外设号 TEXT NOT NULL DEFAULT '',
  幂等键 TEXT NOT NULL DEFAULT '',
  票态 TEXT NOT NULL,
  轮次 INTEGER NOT NULL,
  关联证据 TEXT NOT NULL DEFAULT '',
  回包文案 TEXT NOT NULL DEFAULT '',
  线程号 INTEGER NOT NULL DEFAULT 0,
  记时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 仲裁清态 (
  清态号 TEXT PRIMARY KEY,
  总线键 TEXT NOT NULL UNIQUE,
  轮次 INTEGER NOT NULL DEFAULT 1,
  清态主号 TEXT NOT NULL DEFAULT '',
  写时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 空桩 (
  名 TEXT PRIMARY KEY,
  状态 TEXT NOT NULL DEFAULT '空桩'
);
CREATE INDEX IF NOT EXISTS idx_仲裁证据_总线 ON 仲裁证据(总线键);
CREATE INDEX IF NOT EXISTS idx_争线票_总线 ON 争线票(总线键);
CREATE INDEX IF NOT EXISTS idx_仲裁湾_态 ON 仲裁湾(态);
-- DB 级双胜出硬闸：同一总线至多一条有效租约
CREATE UNIQUE INDEX IF NOT EXISTS 唯一有效租约每总线
  ON 租约簿(总线键) WHERE 态='有效';
-- DB 级双胜出硬闸：同一总线至多一枚带租约的开会话
CREATE UNIQUE INDEX IF NOT EXISTS 唯一开会话每总线
  ON 会话廊(总线键) WHERE 态='开' AND 租约号<>'';
"""


def 初始化(c: sqlite3.Connection) -> None:
    """建仲裁表、补冲突账列、落双胜出硬闸索引、把空桩状态翻为已落。"""
    c.executescript(_SCHEMA)
    # 冲突账补两列（老库平滑迁移）
    列 = {r[1] for r in c.execute("PRAGMA table_info(冲突账)").fetchall()}
    if "败方主号" not in 列:
        c.execute("ALTER TABLE 冲突账 ADD COLUMN 败方主号 TEXT NOT NULL DEFAULT ''")
    if "落败文案" not in 列:
        c.execute("ALTER TABLE 冲突账 ADD COLUMN 落败文案 TEXT NOT NULL DEFAULT ''")
    c.execute(
        "INSERT INTO 空桩(名,状态) VALUES(?, '已落·同票胜出臂') "
        "ON CONFLICT(名) DO UPDATE SET 状态='已落·同票胜出臂'",
        (模块名,),
    )
    c.commit()


@contextmanager
def _立即事务(c: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """以 autocommit 连接态显式开 IMMEDIATE 写事务，串行化并发争线。"""
    旧隔离 = c.isolation_level
    c.isolation_level = None
    c.execute("BEGIN IMMEDIATE")
    try:
        yield c
        c.execute("COMMIT")
    except Exception:
        c.execute("ROLLBACK")
        raise
    finally:
        c.isolation_level = 旧隔离


def _取湾(c: sqlite3.Connection, 总线键: str) -> sqlite3.Row | None:
    return c.execute("SELECT * FROM 仲裁湾 WHERE 总线键=?", (总线键,)).fetchone()


def _证据在(c: sqlite3.Connection, 证据号: str) -> bool:
    if not 证据号:
        return False
    return (
        c.execute("SELECT 1 FROM 仲裁证据 WHERE 证据号=?", (证据号,)).fetchone() is not None
    )


def _写胜出(c, *, 总线键: str, 轮次: int, 主号: str, 外设号: str,
            幂等键: str, ts: str, 线程号: int) -> dict[str, Any]:
    """同票写入：租约 / 会话 / 总线占用 / 证据 / 湾裁决 / 票，全在当前事务内。"""
    争线号 = 新号("争线")
    租约号 = 新号("租约")
    会话号 = 新号("会话")
    证据号 = 新号("证据")
    裁决钉 = "钉-" + uuid.uuid4().hex[:12]
    指纹原料 = "|".join([总线键, str(轮次), 主号, 争线号, 租约号, 会话号, 证据号, 架构臂])
    证据指纹 = hashlib.sha256(指纹原料.encode("utf-8")).hexdigest()[:16]
    摘要 = f"{主号} 同票胜出 · {总线键} · 第{轮次}轮 · 证据{证据号}"
    外设 = 外设号 or f"仲裁主:{主号}"

    c.execute(
        "INSERT INTO 租约簿(租约号,总线键,持有会话,世代,态,开时,释时) "
        "VALUES(?,?,?,1,'有效',?,'')",
        (租约号, 总线键, 会话号, ts),
    )
    c.execute(
        "INSERT INTO 会话廊(会话号,外设号,总线键,租约号,态,幂等键,开时,关时) "
        "VALUES(?,?,?,?, '开', ?, ?, '')",
        (会话号, 外设, 总线键, 租约号, 幂等键 or "", ts),
    )
    c.execute(
        "UPDATE 总线台 SET 占用态='占用', 持有租约=?, 更新时=? WHERE 总线键=?",
        (租约号, ts, 总线键),
    )
    c.execute(
        "INSERT INTO 仲裁证据(证据号,总线键,轮次,胜出进程号,租约号,会话号,"
        "争线号,证据指纹,架构臂,写时) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (证据号, 总线键, 轮次, 主号, 租约号, 会话号, 争线号, 证据指纹, 架构臂, ts),
    )
    c.execute(
        "UPDATE 仲裁湾 SET 态='已决', 胜出进程号=?, 胜出租约=?, 胜出会话=?, "
        "胜出摘要=?, 证据号=?, 裁决钉=?, 更新时=? WHERE 总线键=?",
        (主号, 租约号, 会话号, 摘要, 证据号, 裁决钉, ts, 总线键),
    )
    c.execute(
        "INSERT INTO 争线票(争线号,总线键,主号,外设号,幂等键,票态,轮次,"
        "关联证据,回包文案,线程号,记时) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (争线号, 总线键, 主号, 外设, 幂等键 or "", "胜出", 轮次,
         证据号, f"争线胜出：{摘要}", 线程号, ts),
    )
    return {
        "胜出": True,
        "结果": "胜出",
        "架构臂": 架构臂,
        "总线键": 总线键,
        "轮次": 轮次,
        "主号": 主号,
        # 胜出徽章的键名就叫“胜出进程号”，与有效租约同源
        "胜出进程号": 主号,
        "争线号": 争线号,
        "租约号": 租约号,
        "会话号": 会话号,
        "证据号": 证据号,
        "裁决钉": 裁决钉,
        "证据指纹": 证据指纹,
        "胜出摘要": 摘要,
        "线程号": 线程号,
        "文案": f"争线胜出：{摘要}",
    }


def _写落败(c, *, 总线键: str, 轮次: int, 主号: str, 外设号: str,
            幂等键: str, ts: str, 线程号: int, 胜主: str, 胜租: str,
            关联证据: str, 理由: str, 整拒: bool) -> dict[str, Any]:
    """败方失败闭：空账会话（关、无租约）+ 冲突账 + 败票，全部同事务落库。"""
    争线号 = 新号("争线")
    败会话号 = 新号("会话")
    冲突号 = 新号("冲突")
    文案 = 落败文案(总线键, 胜主, 理由)
    外设 = 外设号 or f"仲裁主:{主号}"
    票态 = "整拒" if 整拒 else "落败"

    # 败方空账：会话在册但态=关、租约号为空 —— 刷新后仍可复现“空手”
    c.execute(
        "INSERT INTO 会话廊(会话号,外设号,总线键,租约号,态,幂等键,开时,关时) "
        "VALUES(?,?,?,'','关',?,?,?)",
        (败会话号, 外设, 总线键, 幂等键 or "", ts, ts),
    )
    c.execute(
        "INSERT INTO 冲突账(冲突号,总线键,败方会话,胜出租约,错码,记时,"
        "败方主号,落败文案) VALUES(?,?,?,?,?,?,?,?)",
        (冲突号, 总线键, 败会话号, 胜租 or "", 错码_双主胜出, ts, 主号, 文案),
    )
    c.execute(
        "INSERT INTO 争线票(争线号,总线键,主号,外设号,幂等键,票态,轮次,"
        "关联证据,回包文案,线程号,记时) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (争线号, 总线键, 主号, 外设, 幂等键 or "", 票态, 轮次,
         关联证据 or "", 文案, 线程号, ts),
    )
    return {
        "胜出": False,
        "结果": 票态,
        "架构臂": 架构臂,
        "总线键": 总线键,
        "轮次": 轮次,
        "主号": 主号,
        "败方会话": 败会话号,
        "冲突号": 冲突号,
        "胜出进程号": 胜主 or "",
        "胜出租约": 胜租 or "",
        "错码": 错码_双主胜出,
        "文案": 文案,
        "线程号": 线程号,
    }


def 争线(c: sqlite3.Connection, *, 总线键: str, 主号: str = "",
         外设号: str = "", 幂等键: str = "", 线程号: int = 0) -> dict[str, Any]:
    """一次多主争线。真并发安全：调用方每个线程必须使用各自的连接。

    胜出返回结构化结果；落败 / 整拒在落账提交后抛 :class:`仲裁异常`，
    其 ``str`` 为固定争线落败文案（HTTP 层映射 409）。
    """
    总线键 = (总线键 or "").strip()
    if not 总线键:
        raise 仲裁异常("争线缺少总线键", 错码="缺总线键")
    主号 = (主号 or "").strip() or f"主-{uuid.uuid4().hex[:8]}"
    线程号 = int(线程号 or threading.get_ident())
    结果: dict[str, Any] | None = None
    旧隔离 = c.isolation_level
    c.isolation_level = None
    c.execute("BEGIN IMMEDIATE")
    try:
        bus = c.execute("SELECT * FROM 总线台 WHERE 总线键=?", (总线键,)).fetchone()
        if bus is None:
            raise 仲裁异常(f"总线不存在：{总线键}", 错码="总线不存在")
        if bus["冻结"] == "是":
            raise 仲裁异常(f"总线已冻结，禁止争线：{总线键}", 错码="总线冻结")

        bay = _取湾(c, 总线键)
        if bay is None:
            ts0 = 现在()
            c.execute(
                "INSERT INTO 仲裁湾(总线键,轮次,态,更新时) VALUES(?,1,'待争',?)",
                (总线键, ts0),
            )
            bay = _取湾(c, 总线键)
        轮次 = int(bay["轮次"])
        ts = 现在()

        已有裁决 = bay["态"] == "已决" and bool(bay["裁决钉"])
        证据仍在 = _证据在(c, bay["证据号"])
        占用租约 = ""
        if bus["占用态"] == "占用" and bus["持有租约"]:
            有效租 = c.execute(
                "SELECT 租约号 FROM 租约簿 WHERE 租约号=? AND 态='有效'",
                (bus["持有租约"],),
            ).fetchone()
            if 有效租 is not None:
                占用租约 = bus["持有租约"]

        if 已有裁决 or 占用租约:
            胜主 = bay["胜出进程号"] if 已有裁决 else ""
            胜租 = bay["胜出租约"] if 已有裁决 else 占用租约
            if 已有裁决 and not 证据仍在:
                理由 = "胜出证据已被抹除但裁决钉仍在，同票胜出臂对再争整拒"
                整拒 = True
            elif 已有裁决:
                理由 = f"同总线第{轮次}轮已有同票胜出主，双主并发失败闭"
                整拒 = False
            else:
                理由 = f"总线已被有效租约 {占用租约} 占用，仲裁面失败闭"
                整拒 = False
            结果 = _写落败(
                c, 总线键=总线键, 轮次=轮次, 主号=主号, 外设号=外设号,
                幂等键=幂等键, ts=ts, 线程号=线程号, 胜主=胜主, 胜租=胜租,
                关联证据=bay["证据号"], 理由=理由, 整拒=整拒,
            )
            c.execute("COMMIT")
        else:
            try:
                结果 = _写胜出(
                    c, 总线键=总线键, 轮次=轮次, 主号=主号, 外设号=外设号,
                    幂等键=幂等键, ts=ts, 线程号=线程号,
                )
                c.execute("COMMIT")
            except sqlite3.IntegrityError:
                # DB 硬闸兜底：整笔胜出回滚（绝不留半截有效租约），
                # 另开一笔把本次争线记为败方冲突，再失败闭。
                c.execute("ROLLBACK")
                c.execute("BEGIN IMMEDIATE")
                结果 = _写落败(
                    c, 总线键=总线键, 轮次=轮次, 主号=主号, 外设号=外设号,
                    幂等键=幂等键, ts=现在(), 线程号=线程号,
                    胜主=bay["胜出进程号"] or "既有胜出主",
                    胜租=bay["胜出租约"] or 占用租约,
                    关联证据=bay["证据号"],
                    理由="双胜出硬闸（唯一约束）触发，失败闭", 整拒=True,
                )
                c.execute("COMMIT")
    except Exception:
        try:
            c.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        c.isolation_level = 旧隔离

    assert 结果 is not None
    if 结果["胜出"]:
        return 结果
    raise 仲裁异常(结果["文案"], 错码=结果["错码"], 详情=结果)


def 清态(c: sqlite3.Connection, 总线键: str, 清态主号: str = "") -> dict[str, Any]:
    """清态一次性写：首写成功并开新轮回到待争；二次清态失败闭。"""
    总线键 = (总线键 or "").strip()
    if not 总线键:
        raise 仲裁异常("清态缺少总线键", 错码="缺总线键")
    with _立即事务(c):
        旧 = c.execute("SELECT * FROM 仲裁清态 WHERE 总线键=?", (总线键,)).fetchone()
        if 旧 is not None:
            raise 仲裁异常(清态二次文案(总线键, 旧["清态号"]), 错码=错码_清态二次)
        bay = _取湾(c, 总线键)
        新轮 = int(bay["轮次"]) + 1 if bay is not None else 1
        清态号 = 新号("清态")
        ts = 现在()
        c.execute(
            "INSERT INTO 仲裁清态(清态号,总线键,轮次,清态主号,写时) "
            "VALUES(?,?,?,?,?)",
            (清态号, 总线键, 新轮, 清态主号 or "仲裁湾", ts),
        )
        if bay is not None:
            c.execute(
                "UPDATE 仲裁湾 SET 轮次=?, 态='待争', 胜出进程号='', 胜出租约='', "
                "胜出会话='', 胜出摘要='', 证据号='', 裁决钉='', 清态号=?, 清态时=?, "
                "更新时=? WHERE 总线键=?",
                (新轮, 清态号, ts, ts, 总线键),
            )
        else:
            c.execute(
                "INSERT INTO 仲裁湾(总线键,轮次,态,清态号,清态时,更新时) "
                "VALUES(?,?,'待争',?,?,?)",
                (总线键, 新轮, 清态号, ts, ts),
            )
    return {"清态": True, "总线键": 总线键, "清态号": 清态号, "轮次": 新轮, "态": "待争"}


def 抹证(c: sqlite3.Connection, 总线键: str) -> dict[str, Any]:
    """抹除当前轮胜出证据行（夹具/核证用）。

    不动裁决钉、不动有效租约与会话：同票臂据此把“证据有无”切为 False，
    而有效胜出水位仍为一；此后再争整拒。
    """
    总线键 = (总线键 or "").strip()
    with _立即事务(c):
        bay = _取湾(c, 总线键)
        if bay is None or not bay["证据号"]:
            raise 仲裁异常(f"无胜出证据可抹：总线键={总线键}", 错码="无证据")
        证据号 = bay["证据号"]
        删除数 = c.execute(
            "DELETE FROM 仲裁证据 WHERE 证据号=? AND 总线键=?", (证据号, 总线键)
        ).rowcount
        c.execute("UPDATE 仲裁湾 SET 更新时=? WHERE 总线键=?", (现在(), 总线键))
    核 = 核证按总线(c, 总线键)
    return {
        "抹证": True,
        "总线键": 总线键,
        "证据号": 证据号,
        "删除证据行": 删除数,
        "证据有无": False,
        "有效胜出数": 核["有效胜出数"],
        "核对位": 核["核对位"],
    }


def 半截胜出未提交(c: sqlite3.Connection, 总线键: str, 主号: str = "半截主") -> dict[str, str]:
    """测试夹具：模拟“半截胜出证已占裁决槽但未提交”的崩溃现场。

    在一个显式事务里写满胜出各表后**回滚**；调用方随后关闭连接并新开连接
    （模拟拉起），应看到总线仍为待争、无任何胜出残留。
    """
    c.isolation_level = None
    c.execute("BEGIN IMMEDIATE")
    try:
        ts = 现在()
        争线号 = 新号("争线")
        租约号 = 新号("租约")
        会话号 = 新号("会话")
        证据号 = 新号("证据")
        裁决钉 = "钉-" + uuid.uuid4().hex[:12]
        c.execute(
            "INSERT INTO 租约簿(租约号,总线键,持有会话,世代,态,开时,释时) "
            "VALUES(?,?,?,1,'有效',?,'')",
            (租约号, 总线键, 会话号, ts),
        )
        c.execute(
            "INSERT INTO 会话廊(会话号,外设号,总线键,租约号,态,幂等键,开时,关时) "
            "VALUES(?,?,?,?, '开', '', ?, '')",
            (会话号, f"仲裁主:{主号}", 总线键, 租约号, ts),
        )
        c.execute(
            "UPDATE 总线台 SET 占用态='占用', 持有租约=?, 更新时=? WHERE 总线键=?",
            (租约号, ts, 总线键),
        )
        c.execute(
            "INSERT INTO 仲裁证据(证据号,总线键,轮次,胜出进程号,租约号,会话号,"
            "争线号,证据指纹,架构臂,写时) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (证据号, 总线键, 1, 主号, 租约号, 会话号, 争线号, "half", 架构臂, ts),
        )
        c.execute(
            "INSERT OR REPLACE INTO 仲裁湾(总线键,轮次,态,胜出进程号,胜出租约,"
            "胜出会话,胜出摘要,证据号,裁决钉,更新时) "
            "VALUES(?,1,'已决',?,?,?,?,?,?,?)",
            (总线键, 主号, 租约号, 会话号, f"{主号} 半截胜出", 证据号, 裁决钉, ts),
        )
        return {"证据号": 证据号, "租约号": 租约号, "会话号": 会话号, "裁决钉": 裁决钉}
    finally:
        c.execute("ROLLBACK")
        c.isolation_level = ""


# ---------------------------------------------------------------------------
# 核证：有效胜出水位的唯一计数源
# ---------------------------------------------------------------------------

def 有效胜出列表(c: sqlite3.Connection, 总线键: str = "") -> list[dict[str, Any]]:
    """当前轮、裁决槽已决且租约仍有效的胜出记录。

    这是“有效胜出数 / 有效胜出水位 / 争线页徽章 / 总线验仲裁格”的**唯一**计数源；
    抹证只让 ``证据有无=False``，不会从本列表剔除（租约与裁决钉仍在）。
    """
    sql = (
        "SELECT b.总线键, b.轮次, b.态 AS 湾态, b.胜出进程号, b.胜出租约, "
        "b.胜出会话, b.胜出摘要, b.证据号 AS 湾证据号, b.裁决钉, b.更新时, "
        "e.证据号 AS 证据行号, e.证据指纹, e.写时 AS 证据写时, "
        "l.态 AS 租约态 "
        "FROM 仲裁湾 b "
        "LEFT JOIN 仲裁证据 e ON e.证据号 = b.证据号 "
        "LEFT JOIN 租约簿 l ON l.租约号 = b.胜出租约 "
        "WHERE b.态='已决' AND b.胜出租约<>'' AND l.态='有效'"
    )
    params: list[Any] = []
    if 总线键:
        sql += " AND b.总线键=?"
        params.append(总线键)
    sql += " ORDER BY b.更新时, b.总线键"
    out = []
    for r in c.execute(sql, params).fetchall():
        d = dict(r)
        d["证据有无"] = bool(d.get("证据行号"))
        d["胜出摘要"] = d.get("胜出摘要") or (
            f"{d['胜出进程号']} 同票胜出 {d['总线键']}"
        )
        out.append(d)
    return out


def 核证按总线(c: sqlite3.Connection, 总线键: str) -> dict[str, Any]:
    """按总线键交回：有效胜出数、胜出摘要、证据有无、核对位。"""
    wins = 有效胜出列表(c, 总线键)  # 只查一次，水位与计数同源
    湾 = _取湾(c, 总线键)
    问题: list[str] = []
    if len(wins) > 1:
        问题.append(
            f"双主胜出红线：总线{总线键}有效胜出{len(wins)}条，恒须为一"
        )
    win = wins[0] if wins else None
    for w in wins:
        if not w["证据有无"]:
            问题.append(
                f"总线{总线键}胜出证据缺失（抹证缺口）：裁决钉{w['裁决钉']}仍在，"
                f"同票臂再争整拒；有效租约{w['胜出租约']}仍有效"
            )
        s = c.execute(
            "SELECT 态, 租约号 FROM 会话廊 WHERE 会话号=?", (w["胜出会话"],)
        ).fetchone()
        if s is None or s["态"] != "开" or s["租约号"] != w["胜出租约"]:
            问题.append(f"总线{总线键}胜出会话{w['胜出会话']}未开或租约不一致")
        bus = c.execute(
            "SELECT 占用态, 持有租约 FROM 总线台 WHERE 总线键=?", (总线键,)
        ).fetchone()
        if bus is None or bus["占用态"] != "占用" or bus["持有租约"] != w["胜出租约"]:
            问题.append(f"总线{总线键}总线台占用未反映胜出租约{w['胜出租约']}")
    if 湾 is not None and 湾["态"] == "已决" and not wins:
        问题.append(f"总线{总线键}裁决槽已决但无有效胜出租约（空账/半截残留）")

    证据有无 = bool(win["证据有无"]) if win is not None else (
        bool(湾 and 湾["证据号"] and _证据在(c, 湾["证据号"]))
    )
    冲突 = [
        dict(r)
        for r in c.execute(
            "SELECT 冲突号,总线键,败方会话,胜出租约,错码,记时,败方主号,落败文案 "
            "FROM 冲突账 WHERE 总线键=? ORDER BY 记时 DESC, 冲突号 DESC LIMIT 50",
            (总线键,),
        ).fetchall()
    ]
    return {
        "总线键": 总线键,
        "核对位": len(问题) == 0,
        "问题": 问题,
        "有效胜出数": len(wins),
        # 独句：有效胜出水位与核证有效胜出数同一计数源（同一列表长度）
        "有效胜出水位": len(wins),
        "有效胜出": wins,
        "胜出摘要": win["胜出摘要"] if win else "",
        "胜出进程号": win["胜出进程号"] if win else "",
        "证据有无": 证据有无,
        "证据号": 湾["证据号"] if 湾 else "",
        "裁决钉": 湾["裁决钉"] if 湾 else "",
        "湾态": 湾["态"] if 湾 else "无湾",
        "错码": 错码_双主胜出,
        "冲突": 冲突,
    }


def 核证仲裁(c: sqlite3.Connection) -> dict[str, Any]:
    """全湾核证：每条总线一份按键核证 + 总数（同样源自 ``有效胜出列表``）。"""
    所有胜 = 有效胜出列表(c)
    每总线: dict[str, dict[str, Any]] = {}
    for r in c.execute("SELECT 总线键 FROM 仲裁湾 ORDER BY 总线键").fetchall():
        每总线[r["总线键"]] = 核证按总线(c, r["总线键"])
    for w in 所有胜:  # 保证有胜出但湾行齐全的键也被核
        每总线.setdefault(w["总线键"], 核证按总线(c, w["总线键"]))
    问题 = [p for v in 每总线.values() for p in v["问题"]]
    return {
        "核对位": len(问题) == 0,
        "问题": 问题,
        "总线数": len(每总线),
        "有效胜出数": len(所有胜),
        "有效胜出水位": len(所有胜),
        "有效胜出": 所有胜,
        "每总线": 每总线,
        "错码": 错码_双主胜出,
        "架构臂": 架构臂,
    }


def 盘面(c: sqlite3.Connection, 总线键: str) -> dict[str, Any]:
    """争线页一次性盘面：核证（同源）+ 湾态 + 票 + 冲突行 + 败方空手。"""
    核 = 核证按总线(c, 总线键)
    湾 = _取湾(c, 总线键)
    票 = [
        dict(r)
        for r in c.execute(
            "SELECT 争线号,总线键,主号,外设号,票态,轮次,关联证据,回包文案,"
            "线程号,记时 FROM 争线票 WHERE 总线键=? "
            "ORDER BY 记时 DESC, 争线号 DESC LIMIT 100",
            (总线键,),
        ).fetchall()
    ]
    空手 = [
        dict(r)
        for r in c.execute(
            "SELECT 会话号,外设号,总线键,租约号,态,幂等键,开时,关时 "
            "FROM 会话廊 WHERE 总线键=? AND 态='关' AND 租约号='' "
            "ORDER BY 关时 DESC, 会话号 DESC LIMIT 100",
            (总线键,),
        ).fetchall()
    ]
    return {
        "总线键": 总线键,
        "架构臂": 架构臂,
        "湾": dict(湾) if 湾 is not None else None,
        "核证": 核,
        "争线票": 票,
        "冲突账": 核["冲突"],
        "败方空手": 空手,
        "常量": {
            "落败短语": 落败短语,
            "错码": 错码_双主胜出,
            "清态短语": 清态短语,
            "架构臂": 架构臂,
        },
    }


def 对照册(c: sqlite3.Connection) -> dict[str, Any]:
    """单主对照册：对照总线只许一条有效胜出，长度恒一。"""
    核 = 核证按总线(c, 仲裁总线对照)
    return {
        "对照总线": 仲裁总线对照,
        "单主对照主号": "单主-对照01",
        "有效胜出": 核["有效胜出"],
        "有效胜出数": 核["有效胜出数"],
        "有效胜出水位": 核["有效胜出水位"],
        "核对位": 核["核对位"],
        "胜出摘要": 核["胜出摘要"],
        "证据有无": 核["证据有无"],
    }


def 单主对照(c: sqlite3.Connection, 主号: str = "单主-对照01") -> dict[str, Any]:
    """正例：单主占对照总线，返回同票胜出结果与对照册（长度须为一）。"""
    return 争线(c, 总线键=仲裁总线对照, 主号=主号, 外设号="仲裁对照主")


# ---------------------------------------------------------------------------
# 真双线程对撞（仲裁湾专属：服务端真线程 + 屏障同发，禁止前端连点冒充）
# ---------------------------------------------------------------------------

def 双线程对撞(总线键: str, 主号A: str = "", 主号B: str = "",
               外设号: str = "") -> dict[str, Any]:
    """两个真实操作系统线程各持独立连接，Barrier 同步后同时争线。

    返回双方回包、线程标识与撞后按总线核证；调用方据此断言一胜一败、
    有效胜出长度恒一、败方落冲突账且文案固定。
    """
    from app.db import 连接  # 延迟导入，避免导入期环

    总线键 = 总线键 or 仲裁总线双主
    主A = (主号A or "").strip() or f"主甲-{uuid.uuid4().hex[:6]}"
    主B = (主号B or "").strip() or f"主乙-{uuid.uuid4().hex[:6]}"

    管理c = 连接()
    try:
        初始化(管理c)
    finally:
        管理c.close()

    屏障 = threading.Barrier(2)
    锁 = threading.Lock()
    对撞行: list[dict[str, Any]] = []

    def worker(主号: str, 角色: str) -> None:
        条目: dict[str, Any] = {"角色": 角色, "主号": 主号, "线程号": threading.get_ident()}
        c = 连接()  # 每线程独立连接
        try:
            try:
                屏障.wait(timeout=15)
            except threading.BrokenBarrierError:
                条目.update({"胜出": False, "回包": 500, "文案": "对撞屏障破裂"})
                with 锁:
                    对撞行.append(条目)
                return
            try:
                r = 争线(c, 总线键=总线键, 主号=主号, 外设号=外设号,
                        线程号=threading.get_ident())
                条目.update({"胜出": True, "回包": 200, **r})
            except 仲裁异常 as e:
                条目.update({
                    "胜出": False, "回包": 409, "文案": str(e),
                    "错码": e.错码, "详情": e.详情,
                })
            except Exception as e:  # 真线程里不许吞成假成功
                条目.update({"胜出": False, "回包": 500, "文案": f"{type(e).__name__}: {e}"})
            with 锁:
                对撞行.append(条目)
        finally:
            c.close()

    tA = threading.Thread(target=worker, args=(主A, "主甲"), name=f"仲裁对撞-A-{主A}", daemon=True)
    tB = threading.Thread(target=worker, args=(主B, "主乙"), name=f"仲裁对撞-B-{主B}", daemon=True)
    tA.start()
    tB.start()
    tA.join(timeout=30)
    tB.join(timeout=30)
    if tA.is_alive() or tB.is_alive():
        raise 仲裁异常("真双线程对撞超时", 错码="对撞超时")

    核c = 连接()
    try:
        核 = 核证按总线(核c, 总线键)
    finally:
        核c.close()

    对撞行.sort(key=lambda x: x.get("角色", ""))
    胜方 = [x for x in 对撞行 if x.get("胜出")]
    败方 = [x for x in 对撞行 if not x.get("胜出")]
    return {
        "总线键": 总线键,
        "架构臂": 架构臂,
        "对撞": 对撞行,
        "主号表": [主A, 主B],
        "线程号表": [x.get("线程号") for x in 对撞行],
        "真线程": len({x.get("线程号") for x in 对撞行}) == 2,
        "胜出数": len(胜方),
        "败方数": len(败方),
        "败方文案": next((x.get("文案") for x in 败方 if x.get("文案")), ""),
        "核证": 核,
        "有效胜出": 核["有效胜出"],
        "有效胜出数": 核["有效胜出数"],
        "有效胜出水位": 核["有效胜出水位"],
    }


# ---------------------------------------------------------------------------
# 复位 / 种子
# ---------------------------------------------------------------------------

def 仲裁复位(c: sqlite3.Connection) -> dict[str, Any]:
    """清空仲裁域并重新播入仲裁湾专属总线（核心共享表中的仲裁总线行一并重建）。"""
    初始化(c)
    for t in ("争线票", "仲裁证据", "仲裁清态", "仲裁湾"):
        c.execute(f"DELETE FROM {t}")
    键集 = [仲裁总线双主, 仲裁总线对照]
    占位 = ",".join("?" * len(键集))
    for t in ("冲突账", "会话廊", "租约簿", "外设册", "总线台"):
        c.execute(f"DELETE FROM {t} WHERE 总线键 IN ({占位})", 键集)
    ts = 现在()
    c.executemany(
        "INSERT INTO 总线台(总线键,板号,总线名,协议,占用态,持有租约,冻结,更新时) "
        "VALUES(?,?,?,?, '空闲','','否',?)",
        [(k, 板, 名, 协议, ts) for k, 板, 名, 协议 in _BUS_种子],
    )
    c.executemany(
        "INSERT INTO 外设册(外设号,板号,总线键,名,地址摘要,入册时) "
        "VALUES(?,?,?,?,?,?)",
        [(号, 板, 键, 名, 址, ts) for 号, 板, 键, 名, 址 in _外设种子],
    )
    c.commit()
    return 核证仲裁(c)


def 全复位(c: sqlite3.Connection) -> dict[str, Any]:
    """主演示复位 + 仲裁复位，得到一套自洽世界（测试 / 页面复位用）。"""
    from app.modules import 总线外设闩

    总线外设闩.演示复位(c)
    return 仲裁复位(c)
