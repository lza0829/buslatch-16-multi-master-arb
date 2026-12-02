import React from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import 入口 from "./pages/入口.jsx";
import 板卡册 from "./pages/板卡册.jsx";
import 外设册 from "./pages/外设册.jsx";
import 总线台 from "./pages/总线台.jsx";
import 租约簿 from "./pages/租约簿.jsx";
import 会话廊 from "./pages/会话廊.jsx";
import 冲突账 from "./pages/冲突账.jsx";
import 总线验 from "./pages/总线验.jsx";
import 仲裁湾 from "./pages/仲裁湾.jsx";

const 链 = [
  ["/", "入口"],
  ["/板卡册", "板卡册"],
  ["/外设册", "外设册"],
  ["/总线台", "总线台"],
  ["/租约簿", "租约簿"],
  ["/会话廊", "会话廊"],
  ["/冲突账", "冲突账"],
  ["/总线验", "总线验"],
  ["/仲裁湾", "仲裁湾"],
];

export default function App() {
  return (
    <div className="壳">
      <header className="顶栏">
        <div className="顶内">
          <div className="牌">
            <div className="牌英">Buslatch · Embedded Bus</div>
            <h1 className="牌名">总线闩</h1>
          </div>
          <p className="牌骨">
            外设入册后开会话须占总线租约；同线第二开失败闭落冲突账。
            多主争线走仲裁湾同票胜出臂：争线与胜出证据同笔，真双线程对撞恒一胜，抹证再争整拒。
          </p>
          <div className="牌脚">EMBED · :7400</div>
        </div>
        <div className="总线纹" aria-hidden="true" />
      </header>
      <nav className="横导">
        <div className="导内">
          {链.map(([to, l]) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "亮" : "")}>
              {l}
            </NavLink>
          ))}
        </div>
      </nav>
      <main className="主">
        <Routes>
          <Route path="/" element={<入口 />} />
          <Route path="/板卡册" element={<板卡册 />} />
          <Route path="/外设册" element={<外设册 />} />
          <Route path="/总线台" element={<总线台 />} />
          <Route path="/租约簿" element={<租约簿 />} />
          <Route path="/会话廊" element={<会话廊 />} />
          <Route path="/冲突账" element={<冲突账 />} />
          <Route path="/总线验" element={<总线验 />} />
          <Route path="/仲裁湾" element={<仲裁湾 />} />
          <Route path="/争线" element={<仲裁湾 />} />
          <Route path="*" element={<仲裁湾 />} />
        </Routes>
      </main>
    </div>
  );
}
