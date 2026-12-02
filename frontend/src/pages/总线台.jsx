import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { 取 } from "../api.js";
import Table from "../Table.jsx";

export default function 总线台() {
  const [rows, setRows] = useState([]);
  const [仲裁, set仲裁] = useState(null);
  const reload = () => {
    取("/总线台").then(setRows);
    取("/仲裁湾/核证").then(set仲裁).catch(() => {});
  };
  useEffect(() => { reload(); }, []);
  const 胜出 = 仲裁?.有效胜出 || [];
  return (
    <div>
      <h1 className="题">总线台</h1>
      <p className="述">每条总线的协议、占用态与持有租约。占用绿必须能对上有效租约；仲裁胜出徽章与租约簿、仲裁核证同一计数源。</p>
      <div className="行">
        <button className="次" onClick={reload}>刷新</button>
        <Link className="页链" to="/仲裁湾">打开仲裁湾 · 真双线程对撞 →</Link>
      </div>

      <h2 className="题" style={{ fontSize: "1.15rem" }}>仲裁胜出（同源核证）</h2>
      {胜出.length === 0 ? (
        <p className="空">暂无仲裁有效胜出；可到仲裁湾执行单主对照或真双线程对撞。</p>
      ) : (
        <div className="格" data-testid="总线台仲裁胜出">
          {胜出.map((w) => (
            <div className="格项" key={w.胜出进程号} data-testid="总线台胜出徽章"
                 data-胜出进程号={w.胜出进程号}
                 style={{ borderTop: "4px solid var(--ok)" }}>
              <b style={{ color: "var(--ok)", fontSize: "1.05rem" }}>{w.胜出进程号}</b>
              <span>{w.总线键} · {w.证据有无 ? "证据同票" : "证据已抹"}</span>
            </div>
          ))}
        </div>
      )}

      <h2 className="题" style={{ fontSize: "1.15rem", marginTop: "1.2rem" }}>总线台账</h2>
      <Table rows={rows} />
    </div>
  );
}
