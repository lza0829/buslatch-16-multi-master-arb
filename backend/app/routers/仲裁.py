"""多主仲裁账 · 仲裁湾 HTTP 面。

所有写裁决都走 ``多主仲裁账.争线`` 的同票事务；本路由只做入参归一与
409 映射。路径同时提供契约里出现的别名（/争线、/仲裁核 等），
但计数源始终是模块内 ``有效胜出列表``。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from app.db import 连接
from app.modules import 多主仲裁账 as 仲裁

仲裁api = APIRouter(tags=["仲裁湾"])


def _归一总线键(*候选: Any) -> str:
    for v in 候选:
        if v is not None and str(v).strip():
            return str(v).strip()
    return ""


class 争线入(BaseModel):
    model_config = ConfigDict(extra="allow")

    总线键: str = ""
    总线: str = ""
    bus_key: str = ""
    bus: str = ""
    主号: str = ""
    主字段: str = ""  # 承接别名 “主”
    胜出进程号: str = ""
    master: str = ""
    外设号: str = ""
    幂等键: str = ""

    def 取总线键(self) -> str:
        extra = self.model_extra or {}
        return _归一总线键(
            self.总线键, self.总线, self.bus_key, self.bus,
            extra.get("总线键"), extra.get("总线"), extra.get("bus_key"),
        )

    def 取主号(self) -> str:
        extra = self.model_extra or {}
        别名主 = extra.get("主")
        return str(
            self.主号 or self.主字段 or self.胜出进程号 or self.master
            or 别名主 or extra.get("master") or ""
        ).strip()


class 对撞入(BaseModel):
    model_config = ConfigDict(extra="allow")

    总线键: str = ""
    总线: str = ""
    bus_key: str = ""
    主号A: str = ""
    主号B: str = ""
    主甲: str = ""
    主乙: str = ""
    主A: str = ""
    主B: str = ""
    外设号: str = ""

    def 取总线键(self) -> str:
        extra = self.model_extra or {}
        return _归一总线键(
            self.总线键, self.总线, self.bus_key,
            extra.get("总线键"), extra.get("总线"), extra.get("bus_key"),
        )

    def 取甲主号(self) -> str:
        return self.主号A or self.主甲 or self.主A or ""

    def 取乙主号(self) -> str:
        return self.主号B or self.主乙 or self.主B or ""


class 清态入(BaseModel):
    model_config = ConfigDict(extra="allow")
    总线键: str = ""
    总线: str = ""
    清态主号: str = ""

    def 取总线键(self) -> str:
        return _归一总线键(self.总线键, self.总线)


class 抹证入(BaseModel):
    model_config = ConfigDict(extra="allow")
    总线键: str = ""
    总线: str = ""

    def 取总线键(self) -> str:
        return _归一总线键(self.总线键, self.总线)


def _查核(c, 键: str):
    if 键:
        return 仲裁.核证按总线(c, 键)
    return 仲裁.核证仲裁(c)


# ---------------------------------------------------------------------------
# 读面：核证 / 盘面 / 对照册
# ---------------------------------------------------------------------------

@仲裁api.get("/仲裁湾/核证")
@仲裁api.get("/仲裁核")
@仲裁api.get("/仲裁湾/核证/")
def 仲裁核证(总线键: str = "", 总线: str = ""):
    键 = _归一总线键(总线键, 总线)
    c = 连接()
    try:
        return _查核(c, 键)
    finally:
        c.close()


@仲裁api.get("/仲裁湾/盘面")
@仲裁api.get("/仲裁湾/争线页")
@仲裁api.get("/争线页")
def 仲裁盘面(总线键: str = 仲裁.仲裁总线双主, 总线: str = ""):
    键 = _归一总线键(总线键, 总线) or 仲裁.仲裁总线双主
    c = 连接()
    try:
        return 仲裁.盘面(c, 键)
    finally:
        c.close()


@仲裁api.get("/仲裁湾/对照册")
@仲裁api.get("/单主对照册")
def 单主对照册():
    c = 连接()
    try:
        return 仲裁.对照册(c)
    finally:
        c.close()


# ---------------------------------------------------------------------------
# 写面：争线 / 真双线程对撞 / 清态 / 抹证 / 复位 / 单主对照
# ---------------------------------------------------------------------------

@仲裁api.post("/仲裁湾/争线")
@仲裁api.post("/争线")
@仲裁api.post("/仲裁/争线")
def 仲裁争线(body: 争线入):
    键 = body.取总线键() or 仲裁.仲裁总线双主
    c = 连接()
    try:
        return 仲裁.争线(
            c, 总线键=键, 主号=body.取主号(),
            外设号=body.外设号, 幂等键=body.幂等键,
        )
    except 仲裁.仲裁异常 as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    finally:
        c.close()


@仲裁api.post("/仲裁湾/对撞")
@仲裁api.post("/争线/双线程对撞")
@仲裁api.post("/仲裁湾/真双线程对撞")
def 仲裁对撞(body: 对撞入):
    键 = body.取总线键() or 仲裁.仲裁总线双主
    try:
        return 仲裁.双线程对撞(
            键, 主号A=body.取甲主号(), 主号B=body.取乙主号(),
            外设号=body.外设号,
        )
    except 仲裁.仲裁异常 as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@仲裁api.post("/仲裁湾/清态")
@仲裁api.post("/清态")
def 仲裁清态(body: 清态入):
    键 = body.取总线键() or 仲裁.仲裁总线双主
    c = 连接()
    try:
        return 仲裁.清态(c, 键, 清态主号=body.清态主号)
    except 仲裁.仲裁异常 as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    finally:
        c.close()


@仲裁api.post("/仲裁湾/抹证")
@仲裁api.post("/抹证")
def 仲裁抹证(body: 抹证入):
    键 = body.取总线键() or 仲裁.仲裁总线双主
    c = 连接()
    try:
        return 仲裁.抹证(c, 键)
    except 仲裁.仲裁异常 as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    finally:
        c.close()


@仲裁api.post("/仲裁湾/复位")
@仲裁api.post("/仲裁复位")
def 仲裁复位():
    c = 连接()
    try:
        return 仲裁.全复位(c)
    finally:
        c.close()


@仲裁api.post("/仲裁湾/单主对照")
@仲裁api.post("/单主对照")
def 仲裁单主对照(body: 争线入 | None = None):
    c = 连接()
    try:
        主号 = body.取主号() if body is not None else ""
        return 仲裁.单主对照(c, 主号=主号 or "单主-对照01")
    except 仲裁.仲裁异常 as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    finally:
        c.close()
