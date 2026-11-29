# -*- coding: utf-8 -*-
"""实时模拟引擎：复刻 engine.py 纯创业板版的红利比信号状态机，状态持久化到 SQLite。

规则（与回测/聚宽口径一致）：
  ① 连续 5 日红利比 < 0.40 → 开启新一轮，每日定投买入（单份 = 本轮资金 ÷ 500）
  ② 连续 5 日 > 0.60 → 停止买入
  ③ 连续 5 日 > 0.70 → 卖出一半
  ④ 随后连续 5 日 < 0.70 → 清仓持有现金，等下一轮
交易标的：创业板 ETF 159915；红利比 = 创业板指 / 中证红利。
"""
import json
import os
import sqlite3
import threading
from datetime import datetime

import live_data

PARAMS = dict(
    confirm=5,
    r_low=0.40,
    r_stop=0.60,
    r_high=0.70,
    dca_units=500,
)

DEFAULT_STATE = dict(
    phase='WAIT',          # WAIT = 空仓等待；CYB = 创业板持仓中
    in_round=False,
    buy_enabled=True,
    half_sold=False,
    low_days=0,
    stop_days=0,
    high_days=0,
    below_high_days=0,
    cash=0.0,
    shares=0.0,            # 持仓 ETF 份额
    round_no=0,
    round_capital=0.0,
    dca_unit=0.0,
    init_capital=100000.0,
    last_date=None,
    last_ratio=None,
    last_cyb=None,
    last_div=None,
)


class LiveEngine:
    def __init__(self, db_path, init_capital=100000.0):
        self.db_path = db_path
        self.init_capital = init_capital
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self._init_db()
        self.state = self._load_state()

    # ---------- 数据库 ----------
    def _conn(self):
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._lock, self._conn() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS kv (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT, round_no INTEGER, action TEXT,
                    ratio REAL, cyb REAL, div REAL, nav REAL,
                    amount REAL, shares REAL, pnl REAL, note TEXT
                );
                CREATE TABLE IF NOT EXISTS equity (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT UNIQUE, ratio REAL, cyb REAL, div REAL,
                    phase TEXT, cash REAL, position_value REAL, total REAL
                );
            """)
            c.commit()

    def _load_state(self):
        with self._lock, self._conn() as c:
            row = c.execute("SELECT value FROM kv WHERE key='state'").fetchone()
        if row:
            s = dict(DEFAULT_STATE)
            s.update(json.loads(row["value"]))
            return s
        # 首次运行：初始化
        s = dict(DEFAULT_STATE)
        s["cash"] = self.init_capital
        s["init_capital"] = self.init_capital
        s.update(PARAMS)
        with self._lock, self._conn() as c:
            c.execute("INSERT OR REPLACE INTO kv(key,value) VALUES('state',?)",
                      (json.dumps(s, ensure_ascii=False),))
            c.execute(
                "INSERT INTO trades(date,round_no,action,ratio,nav,amount,shares,note)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (datetime.now().strftime("%Y-%m-%d"), 0, "初始持有现金",
                 None, None, self.init_capital, 0.0,
                 "只交易创业板，等待红利比跌破 0.40"),
            )
            c.commit()
        return s

    def _save_state(self):
        with self._lock, self._conn() as c:
            c.execute("INSERT OR REPLACE INTO kv(key,value) VALUES('state',?)",
                      (json.dumps(self.state, ensure_ascii=False),))
            c.commit()

    def _record_trade(self, date, round_no, action, ratio, cyb, div, nav,
                      amount, shares, pnl, note):
        with self._lock, self._conn() as c:
            c.execute(
                "INSERT INTO trades(date,round_no,action,ratio,cyb,div,nav,amount,shares,pnl,note)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (date, round_no, action,
                 round(ratio, 4) if ratio is not None else None,
                 round(cyb, 2) if cyb is not None else None,
                 round(div, 2) if div is not None else None,
                 round(nav, 4) if nav is not None else None,
                 round(amount, 2) if amount is not None else None,
                 round(shares, 2) if shares is not None else None,
                 round(pnl, 2) if pnl is not None else None, note),
            )
            c.commit()

    def _record_equity(self, date, ratio, cyb, div, nav):
        s = self.state
        position_value = s["shares"] * nav
        total = s["cash"] + position_value
        with self._lock, self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO equity(date,ratio,cyb,div,phase,cash,position_value,total)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (date, round(ratio, 4) if ratio is not None else None,
                 round(cyb, 2) if cyb is not None else None,
                 round(div, 2) if div is not None else None,
                 s["phase"], round(s["cash"], 2), round(position_value, 2), round(total, 2)),
            )
            c.commit()

    # ---------- 核心交易逻辑 ----------
    def _buy_dca(self, date, ratio, cyb_idx, div_idx, nav):
        s = self.state
        if s["dca_unit"] <= 0 or s["cash"] < 1.0 or nav is None or nav <= 0:
            return
        amount = min(s["dca_unit"], s["cash"])
        shares = amount / nav
        s["shares"] += shares
        s["cash"] -= amount
        self._record_trade(date, s["round_no"], "定投买入", ratio, cyb_idx, div_idx,
                           nav, amount, shares, None, "红利比低位区间，每日定投一份")

    def step(self, date, ratio, cyb_idx, div_idx, nav):
        """执行一个交易日的信号判断与交易。nav = 当日 ETF 成交价（模拟）。"""
        s = self.state
        if ratio is None or nav is None:
            return False

        # 更新连续天数
        s["low_days"] = s["low_days"] + 1 if ratio < s["r_low"] else 0
        s["stop_days"] = s["stop_days"] + 1 if ratio > s["r_stop"] else 0
        s["high_days"] = s["high_days"] + 1 if ratio > s["r_high"] else 0
        s["below_high_days"] = s["below_high_days"] + 1 if ratio < s["r_high"] else 0

        if s["phase"] == "WAIT":
            # ① 连续低 → 开启新一轮
            if s["low_days"] >= s["confirm"]:
                s["round_no"] += 1
                s["round_capital"] = s["cash"]
                s["dca_unit"] = s["round_capital"] / s["dca_units"]
                s["phase"] = "CYB"
                s["in_round"] = True
                s["buy_enabled"] = True
                s["half_sold"] = False
                self._record_trade(
                    date, s["round_no"], "开启创业板轮次", ratio, cyb_idx, div_idx,
                    None, s["cash"], 0.0, 0.0,
                    f"红利比连续 {s['confirm']} 日低于 {s['r_low']}，开始定投（单份 {s['dca_unit']:.2f}）")
                self._buy_dca(date, ratio, cyb_idx, div_idx, nav)

        elif s["phase"] == "CYB":
            # ② 停止买入
            if s["stop_days"] >= s["confirm"] and s["buy_enabled"]:
                s["buy_enabled"] = False
                self._record_trade(
                    date, s["round_no"], "停止买入", ratio, cyb_idx, div_idx,
                    None, None, None, None,
                    f"红利比连续 {s['confirm']} 日高于 {s['r_stop']}，停止定投")
            # 定投
            if s["buy_enabled"] and not s["half_sold"]:
                self._buy_dca(date, ratio, cyb_idx, div_idx, nav)
            # ③ 止盈一半
            if s["high_days"] >= s["confirm"] and not s["half_sold"] and s["shares"] > 0:
                sell_shares = s["shares"] / 2.0
                proceeds = sell_shares * nav
                s["shares"] -= sell_shares
                s["cash"] += proceeds
                s["half_sold"] = True
                s["below_high_days"] = 0
                self._record_trade(
                    date, s["round_no"], "止盈一半", ratio, cyb_idx, div_idx,
                    nav, proceeds, sell_shares, None,
                    f"红利比连续 {s['confirm']} 日高于 {s['r_high']}，卖出一半持仓")
            # ④ 清仓
            if s["half_sold"] and s["below_high_days"] >= s["confirm"] and s["shares"] > 0:
                proceeds = s["shares"] * nav
                s["cash"] += proceeds
                left = s["shares"]
                s["shares"] = 0.0
                self._record_trade(
                    date, s["round_no"], "清仓创业板，持有现金", ratio, cyb_idx, div_idx,
                    nav, proceeds, left, None,
                    f"红利比回落至 {s['r_high']} 以下，清仓等待下一轮")
                s["phase"] = "WAIT"
                s["in_round"] = False
                s["buy_enabled"] = True
                s["half_sold"] = False
                s["dca_unit"] = 0.0
                s["round_capital"] = 0.0

        s["last_date"] = date
        s["last_ratio"] = ratio
        s["last_cyb"] = cyb_idx
        s["last_div"] = div_idx
        self._save_state()
        self._record_equity(date, ratio, cyb_idx, div_idx, nav)
        return True

    def run_daily(self, date=None, force=False):
        """取实时价并执行一天的交易。force=True 忽略"今日已执行"判断。"""
        today = date or datetime.now().strftime("%Y-%m-%d")
        if not force and self.state.get("last_date") == today:
            return dict(executed=False, reason="今日已执行")
        r = live_data.get_ratio_realtime()
        etf = live_data.get_etf_realtime()
        ratio = r.get("ratio")
        nav = etf.get("price")
        if ratio is None or nav is None:
            return dict(executed=False, reason="实时行情不可用")
        ok = self.step(today, ratio, r.get("cyb"), r.get("div"), nav)
        return dict(executed=ok, date=today, ratio=ratio, nav=nav)

    # ---------- 查询 ----------
    def snapshot(self, ratio=None, etf=None, fetch=True):
        """当前账户 + 信号快照（含实时行情）。
        可选传入预取的 ratio/etf（由后台行情线程缓存），避免每次请求都阻塞拉取接口。
        fetch=False 且未传数据时不联网，直接返回 ratio=None（调用方负责稍后重试）。
        """
        s = self.state
        r = ratio
        if r is None and fetch:
            r = live_data.get_ratio_realtime()
        etf = etf
        if etf is None and fetch:
            etf = live_data.get_etf_realtime()
        # 缓存未就绪（fetch=False）时 r/etf 可能为 None，统一兜底避免崩溃
        r = r or {}
        etf = etf or {}
        nav = etf.get("price") or s.get("last_cyb")  # 兜底
        position_value = s["shares"] * (nav or 0)
        total = s["cash"] + position_value
        init = s["init_capital"]
        total_return = (total / init - 1.0) if init > 0 else 0.0
        # 当日收益：用今日净值快照 vs 昨日
        yesterday_total = self._yesterday_total()
        day_return = (total / yesterday_total - 1.0) if yesterday_total and yesterday_total > 0 else 0.0
        phase_label = "创业板持仓中" if s["phase"] == "CYB" else "空仓等待"
        return dict(
            total=round(total, 2),
            cash=round(s["cash"], 2),
            position_value=round(position_value, 2),
            shares=round(s["shares"], 2),
            init_capital=init,
            total_return=round(total_return * 100, 2),
            day_return=round(day_return * 100, 2),
            phase=s["phase"],
            phase_label=phase_label,
            in_round=s["in_round"],
            buy_enabled=s["buy_enabled"],
            half_sold=s["half_sold"],
            round_no=s["round_no"],
            dca_unit=round(s["dca_unit"], 2),
            last_date=s.get("last_date"),
            ratio=r.get("ratio"),
            cyb=r.get("cyb"),
            div=r.get("div"),
            cyb_pct=r.get("cyb_pct"),
            div_pct=r.get("div_pct"),
            stale=r.get("stale"),
            quote_time=r.get("time"),
            thresholds=dict(r_low=s["r_low"], r_stop=s["r_stop"], r_high=s["r_high"],
                            confirm=s["confirm"]),
            streaks=dict(low=s["low_days"], stop=s["stop_days"],
                         high=s["high_days"], below_high=s["below_high_days"]),
            etf_price=nav,
            hint=self._hint(s, r.get("ratio")),
        )

    def _yesterday_total(self):
        with self._lock, self._conn() as c:
            row = c.execute("SELECT total FROM equity ORDER BY date DESC LIMIT 1").fetchone()
        return row["total"] if row else None

    def _hint(self, s, ratio):
        if ratio is None:
            return "行情数据获取中…"
        if s["phase"] == "WAIT":
            if ratio < s["r_low"]:
                return f"红利比 {ratio:.4f} < {s['r_low']}，连续 {s['low_days']}/{s['confirm']} 日，满足后开启定投"
            return f"红利比 {ratio:.4f}，等待连续 {s['confirm']} 日低于 {s['r_low']} 建仓"
        if s["half_sold"]:
            if ratio < s["r_high"]:
                return f"已减半，红利比 {ratio:.4f} < {s['r_high']} 连续 {s['below_high_days']}/{s['confirm']} 日，满足后清仓"
            return f"已减半，等待红利比回落至 {s['r_high']} 以下连续 {s['confirm']} 日清仓"
        if not s["buy_enabled"]:
            if ratio > s["r_high"]:
                return f"已停止买入，红利比 {ratio:.4f} > {s['r_high']} 连续 {s['high_days']}/{s['confirm']} 日，满足后减半"
            return f"已停止买入，等待红利比回落"
        return f"定投中，红利比 {ratio:.4f}，每日买入一份（{s['dca_unit']:.2f} 元）"

    def get_trades(self, limit=200):
        with self._lock, self._conn() as c:
            rows = c.execute(
                "SELECT * FROM trades ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def get_equity(self):
        with self._lock, self._conn() as c:
            rows = c.execute("SELECT * FROM equity ORDER BY date ASC").fetchall()
        return [dict(r) for r in rows]


if __name__ == "__main__":
    eng = LiveEngine(os.path.join(os.path.dirname(__file__), "data", "test_live.db"))
    import pprint
    pprint.pprint(eng.snapshot())
    print("触发一次:", eng.run_daily(force=True))
    pprint.pprint(eng.get_trades(5))
