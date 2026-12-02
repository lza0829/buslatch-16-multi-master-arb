import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { 取, 递 } from "../api.js";
import Table from "../Table.jsx";
import "../仲裁湾.css";

const 默认双主 = "仲裁湾:双主共线SPI";
const 默认对照 = "仲裁湾:单主对照SPI";

function 解析错误(e) {
  const raw = String(e?.message || e || "未知错误");
  try {
    const j = JSON.parse(raw);
    if (j?.detail) return typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
  } catch { /* 非 JSON 回包，原样展示 */ }
  return raw;
}

async function 提交(path, body) {
  try {
    const data = await 递(path, body ?? {});
    return { ok: true, data };
  } catch (e) {
    return { ok: false, detail: 解析错误(e) };
  }
}

export default function 仲裁湾() {
  const [总线列表, set总线列表] = useState([]);
  const [总线键, set总线键] = useState(默认双主);
  const [主甲, set主甲] = useState("主甲-01");
  const [主乙, set主乙] = useState("主乙-02");
  const [盘面, set盘面] = useState(null);
  const [对撞, set对撞] = useState(null);
  const [消息, set消息] = useState("");
  const [错误, set错误] = useState("");
  const [忙碌, set忙碌] = useState("");
  // 仅前端界面态的互斥开关：绝不随请求发送，绝不构成胜出锁
  const [本地互斥, set本地互斥] = useState(false);

  const 刷盘面 = useCallback(async (键 = 总线键) => {
    try {
      const d = await 取(`/仲裁湾/盘面?总线键=${encodeURIComponent(键)}`);
      set盘面(d);
    } catch (e) {
      set错误(解析错误(e));
    }
  }, [总线键]);

  useEffect(() => {
    取("/总线台").then((rows) => {
      set总线列表(rows);
      if (!rows.some((r) => r.总线键 === 默认双主) && rows.length) {
        set总线键(rows[0].总线键);
      }
    }).catch((e) => set错误(解析错误(e)));
  }, []);

  useEffect(() => { 刷盘面(总线键); }, [总线键, 刷盘面]);

  const 动作 = async (名, path, body, 后刷 = true) => {
    set忙碌(名);
    set错误("");
    set消息("");
    const r = await 提交(path, body);
    if (r.ok) {
      set消息(typeof r.data?.文案 === "string" ? r.data.文案 : `${名}完成`);
      if (path.includes("/对撞")) set对撞(r.data);
    } else {
      set错误(r.detail);
    }
    if (后刷) await 刷盘面();
    set忙碌("");
    return r;
  };

  const 真双线程对撞 = () => 动作("对撞", "/仲裁湾/对撞", {
    总线键, 主号A: 主甲 || "主甲-01", 主号B: 主乙 || "主乙-02",
  });
  const 单主争 = (主号) => 动作(`争线-${主号}`, "/仲裁湾/争线", { 总线键, 主号 });
  const 抹证 = () => 动作("抹证", "/仲裁湾/抹证", { 总线键 });
  const 清态 = () => 动作("清态", "/仲裁湾/清态", { 总线键 });
  const 复位 = async () => {
    set对撞(null);
    const r = await 动作("复位", "/仲裁湾/复位", {});
    if (r.ok) {
      set总线键(默认双主);
      await 刷盘面(默认双主);
    }
  };

  const 核 = 盘面?.核证 || null;
  const 胜出 = 核?.有效胜出 || [];
  const 双胜出红线 = 胜出.length > 1;
  const 冲突行 = 盘面?.冲突账 || [];
  const 票行 = 盘面?.争线票 || [];
  const 空手行 = 盘面?.败方空手 || [];

  return (
    <div>
      <h1 className="题">仲裁湾 · 多主争线</h1>
      <p className="湾顶述">
        <span className="湾臂签">全局架构 · 同票胜出臂</span>
        同一总线争线，<b>争线与胜出证据同笔事务</b>：租约、开会话、总线占用、证据、裁决钉一起提交或一起回滚。
        真双线程屏障对撞，失败闭到<b>单胜出</b>；抹证后再争整拒，有效胜出长度恒一。
        核证的“有效胜出数 / 水位”与本页徽章<b>同一计数源</b>，页面不做本地加减。
      </p>

      <div className="湾控">
        <label>
          总线键
          <select value={总线键} onChange={(e) => set总线键(e.target.value)}>
            {总线列表.map((b) => (
              <option key={b.总线键} value={b.总线键}>
                {b.总线键}（{b.协议}·{b.占用态}）
              </option>
            ))}
          </select>
        </label>
        <label>
          主甲进程号（徽章键）
          <input value={主甲} onChange={(e) => set主甲(e.target.value)} />
        </label>
        <label>
          主乙进程号（徽章键）
          <input value={主乙} onChange={(e) => set主乙(e.target.value)} />
        </label>
        <button className="主钮" data-testid="真双线程对撞" disabled={忙碌 === "对撞"} onClick={真双线程对撞}>
          {忙碌 === "对撞" ? "双线程对撞中…" : "⚔ 真双线程同时争线（后端双线程·屏障同发）"}
        </button>
        <button className="次" disabled={!!忙碌} onClick={() => 单主争(主甲 || "主甲-01")}>单主争线·甲</button>
        <button className="次" disabled={!!忙碌} onClick={() => 单主争(主乙 || "主乙-02")}>单主争线·乙</button>
        <button className="次" disabled={!!忙碌} onClick={抹证}>抹证（删证据）</button>
        <button className="次" disabled={!!忙碌} onClick={清态}>清态（一次性）</button>
        <button className="次" disabled={!!忙碌} onClick={复位}>仲裁复位</button>
        <button className="次" onClick={() => 刷盘面()}>刷新盘面</button>
        <button
          type="button"
          className="本地锁"
          data-on={本地互斥}
          aria-pressed={本地互斥}
          title="这只是浏览器本地高亮，不发送给服务端；互斥按钮不算锁，按钮非胜出锁，不是锁"
          onClick={() => set本地互斥((v) => !v)}
        >
          前端互斥按钮：{本地互斥 ? "已按下（仅本地）" : "未按下（仅本地）"}
        </button>
        <span className="本地锁注" data-testid="互斥非锁声明">
          注：前端互斥按钮不算锁（按钮非胜出锁、不是锁）——它的状态不随请求发送；胜负只由服务端同票事务与 DB 唯一硬闸裁决。
          真双线程对撞在后端以两个独立连接 + Barrier 执行，禁止前端连点两次冒充。
        </span>
      </div>

      {错误 && <pre className="码" data-testid="仲裁错误回包">{错误}</pre>}
      {消息 && !错误 && <pre className="码" style={{ borderLeftColor: "var(--ok)" }}>{消息}</pre>}

      {/* 核证条：核对位 / 有效胜出水位（同一计数源）/ 证据有无 / 错码同屏 */}
      {核 && (
        <div className="核证条" data-testid="仲裁核证条">
          <div className={`片 ${核.核对位 ? "片通" : "片断"}`} data-testid="仲裁核对位">
            <b>{核.核对位 ? "核对位通过" : "核对位失败"}</b>
            <span>仲裁核证核对位（按总线键）</span>
          </div>
          <div className="片 片通" data-testid="有效胜出水位">
            <b>{核.有效胜出数}</b>
            <span>有效胜出水位 = 核证有效胜出数（同源 len）</span>
          </div>
          <div className={`片 ${核.证据有无 ? "片通" : "片断"}`} data-testid="证据有无">
            <b>{核.证据有无 ? "证据有" : "证据无"}</b>
            <span>同票胜出证据有无</span>
          </div>
          <div className="片 片码" data-testid="双主胜出错码">
            <b>{核.错码}</b>
            <span>双主胜出错码（冲突账同码）</span>
          </div>
          <div className="片">
            <b style={{ fontSize: "1.05rem" }}>{核.湾态}</b>
            <span>仲裁湾裁决槽态</span>
          </div>
          {双胜出红线 && (
            <div className="红警" data-testid="双胜出红线">
              双主胜出红警：总线 {总线键} 有效胜出长度 = {胜出.length}，恒须为一！
            </div>
          )}
          {!!核.问题?.length && <pre className="码" style={{ flexBasis: "100%" }}>{核.问题.join("\n")}</pre>}
        </div>
      )}

      {/* 收束甲：胜出徽章 与 败方冲突行 同屏可对 */}
      <div className="同屏对">
        <section className="湾卡" data-testid="胜出徽章区">
          <h3>
            胜出徽章
            <span className="小签">键 = 胜出进程号 · 与有效租约同源</span>
          </h3>
          {胜出.length === 0 && <p className="空">当前总线暂无有效胜出（待争）。</p>}
          {胜出.map((w) => (
            <div
              className="徽章"
              key={w.胜出进程号}
              data-testid="胜出徽章"
              data-胜出进程号={w.胜出进程号}
            >
              <div className="徽章键">
                胜出进程号：{w.胜出进程号}
                <em>badge key = 胜出进程号</em>
              </div>
              <div className="徽章细">
                总线键 <code>{w.总线键}</code><br />
                胜出租约 <code>{w.胜出租约}</code> ｜ 胜出会话 <code>{w.胜出会话}</code><br />
                同票证据 <code>{w.证据号 || "（已抹除）"}</code> ｜ 裁决钉 <code>{w.裁决钉}</code><br />
                摘要：{w.胜出摘要}
              </div>
            </div>
          ))}
        </section>

        <section className="湾卡" data-testid="败方冲突区">
          <h3>
            败方冲突行
            <span className="小签">冲突账 · 固定争线落败文案</span>
          </h3>
          {冲突行.length === 0 && <p className="空">暂无败方冲突行。</p>}
          {冲突行.map((r) => (
            <div className="败行" key={r.冲突号} data-testid="败方冲突行" data-败方主号={r.败方主号 || ""}>
              <div className="败行头">
                <span className="败主">败方进程：{r.败方主号 || r.败方会话}</span>
                <span className="错码片">{r.错码}</span>
              </div>
              <div className="败文案" data-testid="败方落败文案">{r.落败文案 || `争线落败：${r.错码}`}</div>
              <div className="败元">
                冲突号 {r.冲突号} ｜ 败方会话 {r.败方会话} ｜ 胜出租约 {r.胜出租约 || "—"} ｜ 记时 {r.记时}
              </div>
            </div>
          ))}
        </section>
      </div>

      {/* 真双线程对撞见证 */}
      {对撞 && (
        <section className="对撞见证" data-testid="对撞见证">
          <h3>真双线程对撞见证（后端 threading + Barrier，每线程独立连接）</h3>
          {对撞.对撞.map((x, i) => (
            <div className="对撞行" key={i}>
              <span>{x.角色} · {x.主号}</span>
              <span className="线程">thread={x.线程号}</span>
              <span className={x.胜出 ? "结胜" : "结败"}>
                {x.胜出 ? `✔ 胜出 200 · ${x.租约号 || ""}` : `✘ 落败 ${x.回包 || 409}`}
              </span>
              <span>{x.结果 || ""}</span>
              <div className="对撞文案">{x.文案 || x.胜出摘要 || ""}</div>
            </div>
          ))}
          <div className="线程证">
            并发见证：{对撞.真线程 ? <b>两个不同 OS 线程</b> : "线程存疑"}
            ｜ 胜出数 {对撞.胜出数} ｜ 败方数 {对撞.败方数}
            ｜ 有效胜出长度 <b data-testid="对撞有效长度">{对撞.有效胜出数}</b>（恒一）
            ｜ 败方固定文案：{对撞.败方文案 || "—"}
          </div>
        </section>
      )}

      <h2 className="题" style={{ fontSize: "1.25rem" }}>争线票与败方空手（刷新后可复现）</h2>
      <div className="湾两表">
        <div>
          <p className="述">每次争线一张票：胜出票关联同票证据，落败/整拒票带回包文案。</p>
          <Table rows={票行} cols={["争线号", "主号", "票态", "轮次", "关联证据", "线程号", "记时"]} />
        </div>
        <div>
          <p className="述">败方空账会话：在册、态=关、租约号为空；刷新页面后仍从服务端复现“空手”。</p>
          <Table rows={空手行} cols={["会话号", "外设号", "总线键", "租约号", "态", "关时"]} />
        </div>
      </div>

      <p className="述">
        相关同改面：
        <Link className="页链" to="/总线台">总线台</Link> ·
        <Link className="页链" to="/租约簿">租约簿</Link> ·
        <Link className="页链" to="/会话廊">会话廊</Link> ·
        <Link className="页链" to="/冲突账">冲突账</Link> ·
        <Link className="页链" to="/总线验">总线验</Link>
      </p>
    </div>
  );
}
