import React, { useEffect, useState } from "react";
import { 取 } from "../api.js";
import Table from "../Table.jsx";

export default function 租约簿() {
  const [rows, setRows] = useState([]);
  const reload = () => 取("/租约簿").then(setRows);
  useEffect(() => { reload(); }, []);
  const 有效 = rows.filter((r) => r.态 === "有效").length;
  return (
    <div>
      <h1 className="题">租约簿</h1>
      <p className="述">
        每条总线的租约世代与状态。多主仲裁下，同一总线键的<b>有效租约长度恒为一</b>；
        仲裁湾胜出徽章与本簿有效租约同源（核证同一计数源）。
      </p>
      <div className="行">
        <button className="次" onClick={reload}>刷新</button>
        <span className="述" style={{ margin: 0 }}>当前有效租约：<b data-testid="租约簿有效数">{有效}</b></span>
      </div>
      <Table rows={rows} />
    </div>
  );
}
