import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { 取 } from "../api.js";

export default function 总线验() {
  const [v, setV] = useState(null);
  const reload = () => 取("/总线验").then(setV);
  useEffect(() => { reload(); }, []);
  const 每总线 = v?.仲裁每总线 || {};
  const 湾行 = Object.values(每总线);
  return (
    <div>
      <h1 className="题">总线验</h1>
      <p className="述">
        占用态、开会话、有效租约三方同票；多主仲裁核证按总线键交回有效胜出数、胜出摘要、证据有无、核对位。
        主链核对位与仲裁核对位同时通过，总核对位才为通过。
      </p>
      <div className="行">
        <button className="次" onClick={reload}>重新核证</button>
        <Link className="页链" to="/仲裁湾">前往仲裁湾真双线程对撞 →</Link>
      </div>
      {v && (
        <>
          <p className={v.核对位 ? "通" : "断"} data-testid="总线验总核对位">
            {v.核对位 ? "总核对位通过（主链 + 仲裁）" : "总核对位失败"}
          </p>
          <div className="格">
            <div className="格项"><b>{v.占用总线数}</b><span>占用总线数</span></div>
            <div className="格项"><b>{v.开会话数}</b><span>开会话数</span></div>
            <div className="格项"><b>{v.有效租约数}</b><span>主链有效租约数</span></div>
            <div className="格项" data-testid="仲裁有效胜出数">
              <b>{v.仲裁有效胜出数 ?? 0}</b><span>仲裁有效胜出水位（同源计数）</span>
            </div>
            <div className="格项">
              <b className={v.仲裁核对位 ? "通" : "断"} data-testid="仲裁核对位">
                {v.仲裁核对位 ? "通过" : "失败"}
              </b>
              <span>仲裁核证核对位</span>
            </div>
            <div className="格项">
              <b style={{ color: "var(--signal)", fontSize: "1.05rem" }} data-testid="仲裁错码">{v.仲裁错码}</b>
              <span>双主胜出错码（冲突账同码）</span>
            </div>
          </div>

          {!!v.问题?.length && <pre className="码">{v.问题.join("\n")}</pre>}
          {!!v.仲裁问题?.length && (
            <pre className="码" data-testid="仲裁问题">{v.仲裁问题.join("\n")}</pre>
          )}

          <h2 className="题" style={{ fontSize: "1.2rem", marginTop: "1.2rem" }}>按总线键仲裁核证</h2>
          <div className="表壳">
            <table className="表">
              <thead>
                <tr>
                  <th>总线键</th><th>湾态</th><th>有效胜出数</th><th>胜出进程号（徽章键）</th>
                  <th>证据有无</th><th>核对位</th><th>胜出摘要</th>
                </tr>
              </thead>
              <tbody>
                {湾行.length === 0 && <tr><td colSpan={7}>暂无仲裁湾总线（先在仲裁湾复位/对撞）</td></tr>}
                {湾行.map((b) => (
                  <tr key={b.总线键} data-testid="总线核证行">
                    <td>{b.总线键}</td>
                    <td>{b.湾态}</td>
                    <td data-testid="行有效胜出数">{b.有效胜出数}</td>
                    <td>{b.胜出进程号 || "—"}</td>
                    <td>{b.证据有无 ? "有" : "无"}</td>
                    <td>{b.核对位 ? "通过" : "失败"}</td>
                    <td>{b.胜出摘要 || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
