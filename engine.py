# -*- coding: utf-8 -*-
"""创业板综合策略回测引擎。

策略 = 原「红利比」择时定投（创业板指 ÷ 中证红利 的比值信号）
     + 2150 点以下的价格网格（每 50 点一档，单档独立 +15% 止盈）。

原策略规则（复刻页面口径，信号连续 N 日确认后当日收盘执行）：
  ① 连续 5 日红利比 < 0.40 → 卖出红利、开始每日定投创业板（单份 = 本轮资金 ÷ 500）
  ② 连续 5 日红利比 > 0.60 → 停止买入，持仓等待
  ③ 连续 5 日红利比 > 0.70 → 卖出一半创业板持仓；随后连续 5 日回到 0.70 以下 → 清仓
  ④ 清仓资金全仓买入红利，等下一轮红利比 < 0.40

新增的价格网格（仅在本轮"建仓期"内生效，即未触发停止买入时）：
  · 档位 2150 / 2100 / … / 1650 共 11 档，档位资金 = 本轮资金 × 网格占比 ÷ 11
  · 收盘价自上而下穿档位时买入该档一份，同一档只持一份
  · 该档浮盈达到 +15%（按创业板指点位计）即卖出该份、落袋；价格重新站上档位后该档再次待命
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

DEFAULT_PARAMS = dict(
    init_capital=100000.0,
    confirm=5,
    r_low=0.40,
    r_stop=0.60,
    r_high=0.70,
    dca_units=500,
    use_dca=True,
    use_grid=True,
    use_div_asset=True,     # False = 只交易创业板，等待期持有现金
    grid_start=2150.0,
    grid_step=50.0,
    grid_levels=11,
    grid_share=0.60,
    grid_tp=0.15,
    grid_mode="fixed",      # fixed = 固定 2150 起；anchor = 从 min(2150, 本轮起点) 起
)


@dataclass
class Result:
    equity: pd.DataFrame
    trades: pd.DataFrame
    rounds: list = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    state: dict = field(default_factory=dict)


def _metrics(equity, init_capital):
    total = equity["total"]
    ret = total.iloc[-1] / init_capital - 1.0
    days = (pd.to_datetime(equity["date"].iloc[-1]) - pd.to_datetime(equity["date"].iloc[0])).days
    years = max(days / 365.25, 1e-9)
    cagr = (1.0 + ret) ** (1.0 / years) - 1.0
    mdd = (total / total.cummax() - 1.0).min()
    daily = total.pct_change().dropna()
    vol = daily.std() * np.sqrt(252)
    sharpe = daily.mean() / daily.std() * np.sqrt(252) if daily.std() > 0 else np.nan
    return dict(
        final=float(total.iloc[-1]),
        total_return=float(ret),
        cagr=float(cagr),
        mdd=float(mdd),
        vol=float(vol),
        sharpe=float(sharpe),
        calmar=float(cagr / abs(mdd)) if mdd < 0 else np.nan,
        years=float(years),
    )


def run_backtest(df, params=None):
    p = dict(DEFAULT_PARAMS)
    if params:
        p.update(params)

    rows = df.to_dict("records")
    levels = [p["grid_start"] - i * p["grid_step"] for i in range(p["grid_levels"])]

    cash = p["init_capital"]
    div_shares = 0.0
    dca_shares = 0.0
    grid_lots = []          # {level, buy_idx, shares, cost, date}

    phase = "DIV"
    round_capital = p["init_capital"]
    dca_unit = round_capital * (1 - p["grid_share"]) / p["dca_units"]
    grid_slot = round_capital * p["grid_share"] / max(len(levels), 1)
    pool_dca = round_capital * (1 - p["grid_share"])
    pool_grid = round_capital * p["grid_share"]
    buy_enabled = True
    half_sold = False

    lt = gt_stop = gt_high = lt_high = 0
    trades = []
    equity_rows = []
    rounds = []

    cur_round = dict(
        no=0, start=None, stop=None, half=None, clear=None,
        cyb_invested=0.0, cyb_proceeds=0.0,
        div_in_date=rows[0]["date"],
        div_in_capital=p["init_capital"] if p["use_div_asset"] else 0.0,
        div_out_date=None, div_out_capital=None,
    )
    rounds.append(cur_round)

    # 原策略初始全仓红利；纯创业板版本初始持有现金
    if p["use_div_asset"]:
        div_shares = cash / rows[0]["nav_div"]
        trades.append(dict(
            日期=rows[0]["date"], 轮次=0, 操作="建仓买入红利", 红利比=round(rows[0]["ratio"], 4),
            创业板指=round(rows[0]["cyb"], 2), 中证红利=round(rows[0]["div"], 2),
            成交净值=round(rows[0]["nav_div"], 4), 金额=round(cash, 2), 份额=round(div_shares, 2),
            盈亏=np.nan, 说明="初始资金全仓中证红利，等待红利比跌破 0.40",
        ))
        cash = 0.0
    else:
        trades.append(dict(
            日期=rows[0]["date"], 轮次=0, 操作="初始持有现金", 红利比=round(rows[0]["ratio"], 4),
            创业板指=round(rows[0]["cyb"], 2), 中证红利=round(rows[0]["div"], 2),
            成交净值=np.nan, 金额=round(cash, 2), 份额=0.0,
            盈亏=np.nan, 说明="只交易创业板，等待红利比跌破 0.40",
        ))

    for i, r in enumerate(rows):
        date, ratio = r["date"], r["ratio"]
        nav_cyb, nav_div = r["nav_cyb"], r["nav_div"]
        cyb_idx, div_idx = r["cyb"], r["div"]
        prev_cyb = rows[i - 1]["cyb"] if i > 0 else cyb_idx

        lt = lt + 1 if ratio < p["r_low"] else 0
        gt_stop = gt_stop + 1 if ratio > p["r_stop"] else 0
        gt_high = gt_high + 1 if ratio > p["r_high"] else 0
        lt_high = lt_high + 1 if ratio < p["r_high"] else 0

        # ① 等待期 → 创业板：新一轮开始
        if phase == "DIV" and lt >= p["confirm"]:
            proceeds = div_shares * nav_div
            cur_round["div_out_date"] = date
            cur_round["div_out_capital"] = proceeds
            if p["use_div_asset"]:
                trades.append(dict(
                    日期=date, 轮次=cur_round["no"], 操作="清仓红利，转入新一轮",
                    红利比=round(ratio, 4), 创业板指=round(cyb_idx, 2), 中证红利=round(div_idx, 2),
                    成交净值=round(nav_div, 4), 金额=round(proceeds, 2), 份额=round(div_shares, 2),
                    盈亏=round(proceeds - cur_round["div_in_capital"], 2),
                    说明=f"红利比连续 {p['confirm']} 日低于 {p['r_low']}，转入创业板定投",
                ))
                cash = proceeds
            else:
                trades.append(dict(
                    日期=date, 轮次=cur_round["no"], 操作="开启创业板轮次",
                    红利比=round(ratio, 4), 创业板指=round(cyb_idx, 2), 中证红利=round(div_idx, 2),
                    成交净值=np.nan, 金额=round(cash, 2), 份额=0.0, 盈亏=0.0,
                    说明=f"红利比连续 {p['confirm']} 日低于 {p['r_low']}，开始定投创业板",
                ))
            div_shares = 0.0
            phase = "CYB"
            round_capital = cash
            # 本轮网格档位：固定 2150 起，或从 min(2150, 起点) 动态向下铺
            anchor = p["grid_start"]
            if p.get("grid_mode") == "anchor":
                anchor = min(p["grid_start"], cyb_idx)
            levels = [anchor - i * p["grid_step"] for i in range(p["grid_levels"])]
            dca_unit = round_capital * (1 - p["grid_share"]) / p["dca_units"]
            grid_slot = round_capital * p["grid_share"] / max(len(levels), 1)
            pool_dca = round_capital * (1 - p["grid_share"])
            pool_grid = round_capital * p["grid_share"]
            buy_enabled, half_sold = True, False
            grid_lots = []

            cur_round = dict(
                no=cur_round["no"] + 1, start=date, stop=None, half=None, clear=None,
                cyb_invested=0.0, cyb_proceeds=0.0,
                div_in_date=date, div_in_capital=proceeds,
                div_out_date=None, div_out_capital=None,
            )
            rounds.append(cur_round)

        # ② 创业板阶段：买入 / 网格 / 止盈
        if phase == "CYB":
            if gt_stop >= p["confirm"]:
                if buy_enabled:
                    cur_round["stop"] = date
                    trades.append(dict(
                        日期=date, 轮次=cur_round["no"], 操作="停止买入", 红利比=round(ratio, 4),
                        创业板指=round(cyb_idx, 2), 中证红利=round(div_idx, 2),
                        成交净值=np.nan, 金额=np.nan, 份额=np.nan, 盈亏=np.nan,
                        说明=f"红利比连续 {p['confirm']} 日高于 {p['r_stop']}，停止定投与网格买入",
                    ))
                buy_enabled = False

            # 网格止盈先于买入：先卖出涨到位的档位
            if p["use_grid"]:
                for lot in list(grid_lots):
                    if cyb_idx >= lot["buy_idx"] * (1 + p["grid_tp"]):
                        shares = lot["shares"]
                        proceeds = shares * nav_cyb
                        pnl = proceeds - lot["cost"]
                        cash += proceeds
                        pool_grid += proceeds
                        grid_lots.remove(lot)
                        cur_round["cyb_proceeds"] += proceeds
                        trades.append(dict(
                            日期=date, 轮次=cur_round["no"], 操作="网格止盈", 档位=lot["level"],
                            红利比=round(ratio, 4), 创业板指=round(cyb_idx, 2), 中证红利=round(div_idx, 2),
                            成交净值=round(nav_cyb, 4), 金额=round(proceeds, 2), 份额=round(shares, 2),
                            盈亏=round(pnl, 2), 持有天数=(pd.Timestamp(date) - pd.Timestamp(lot["date"])).days,
                            说明=f"{lot['level']:.0f} 点档买入（{lot['date']}），涨 {p['grid_tp']*100:.0f}% 卖出",
                        ))

            # 定投
            if p["use_dca"] and buy_enabled and pool_dca > 1.0 and dca_unit > 0:
                amount = min(dca_unit, pool_dca, cash)
                shares = amount / nav_cyb
                dca_shares += shares
                pool_dca -= amount
                cash -= amount
                cur_round["cyb_invested"] += amount
                trades.append(dict(
                    日期=date, 轮次=cur_round["no"], 操作="定投买入", 红利比=round(ratio, 4),
                    创业板指=round(cyb_idx, 2), 中证红利=round(div_idx, 2),
                    成交净值=round(nav_cyb, 4), 金额=round(amount, 2), 份额=round(shares, 2),
                    盈亏=np.nan, 说明="红利比 < 0.40 区间，每日一份",
                ))

            # 网格买入：档位空仓 + 收盘价下穿 → 买入该档一份（同一档同时只持一份）
            if p["use_grid"] and buy_enabled:
                held = {lot["level"] for lot in grid_lots}
                for lv in levels:
                    crossed = prev_cyb > lv >= cyb_idx
                    if not crossed or lv in held or grid_slot <= 0 or pool_grid < grid_slot * 0.999:
                        continue
                    amount = min(grid_slot, pool_grid, cash)
                    shares = amount / nav_cyb
                    pool_grid -= amount
                    cash -= amount
                    cur_round["cyb_invested"] += amount
                    grid_lots.append(dict(level=lv, buy_idx=cyb_idx, shares=shares, cost=amount, date=date))
                    trades.append(dict(
                        日期=date, 轮次=cur_round["no"], 操作="网格买入", 档位=lv,
                        红利比=round(ratio, 4), 创业板指=round(cyb_idx, 2), 中证红利=round(div_idx, 2),
                        成交净值=round(nav_cyb, 4), 金额=round(amount, 2), 份额=round(shares, 2),
                        盈亏=np.nan, 说明=f"{lv:.0f} 点档，下穿触发，目标 +{p['grid_tp']*100:.0f}% 止盈",
                    ))

            # ③ 止盈一半
            if gt_high >= p["confirm"] and not half_sold:
                total_shares = dca_shares + sum(l["shares"] for l in grid_lots)
                if total_shares > 0:
                    sell_shares = total_shares / 2.0
                    proceeds = sell_shares * nav_cyb
                    dca_shares /= 2.0
                    for lot in grid_lots:
                        lot["shares"] /= 2.0
                        lot["cost"] /= 2.0
                    cash += proceeds
                    cur_round["cyb_proceeds"] += proceeds
                    half_sold = True
                    lt_high = 0
                    cur_round["half"] = date
                    trades.append(dict(
                        日期=date, 轮次=cur_round["no"], 操作="止盈一半", 红利比=round(ratio, 4),
                        创业板指=round(cyb_idx, 2), 中证红利=round(div_idx, 2),
                        成交净值=round(nav_cyb, 4), 金额=round(proceeds, 2), 份额=round(sell_shares, 2),
                        盈亏=np.nan, 说明=f"红利比连续 {p['confirm']} 日高于 {p['r_high']}，卖出一半创业板持仓",
                    ))

            # ④ 清仓：原策略转入红利，纯创业板版本持有现金
            if half_sold and lt_high >= p["confirm"]:
                total_shares = dca_shares + sum(l["shares"] for l in grid_lots)
                if total_shares > 0:
                    proceeds = total_shares * nav_cyb
                    cash += proceeds
                    cur_round["cyb_proceeds"] += proceeds
                    dca_shares = 0.0
                    grid_lots = []
                    cur_round["clear"] = date
                    if p["use_div_asset"]:
                        div_shares = cash / nav_div
                        cur_round["div_in_date"] = date
                        cur_round["div_in_capital"] = cash
                        trades.append(dict(
                            日期=date, 轮次=cur_round["no"], 操作="清仓创业板，全仓买入红利",
                            红利比=round(ratio, 4), 创业板指=round(cyb_idx, 2), 中证红利=round(div_idx, 2),
                            成交净值=round(nav_div, 4), 金额=round(cash, 2), 份额=round(div_shares, 2),
                            盈亏=np.nan, 说明=f"红利比回落至 {p['r_high']} 以下，落袋转红利",
                        ))
                        cash = 0.0
                    else:
                        cur_round["div_in_date"] = date
                        cur_round["div_in_capital"] = 0.0
                        trades.append(dict(
                            日期=date, 轮次=cur_round["no"], 操作="清仓创业板，持有现金",
                            红利比=round(ratio, 4), 创业板指=round(cyb_idx, 2), 中证红利=round(div_idx, 2),
                            成交净值=round(nav_cyb, 4), 金额=round(cash, 2), 份额=round(total_shares, 2),
                            盈亏=np.nan, 说明=f"红利比回落至 {p['r_high']} 以下，清仓后等待下一轮",
                        ))
                    pool_dca = 0.0
                    pool_grid = 0.0
                    phase = "DIV"
                    buy_enabled = True
                    half_sold = False

        cyb_value = (dca_shares + sum(l["shares"] for l in grid_lots)) * nav_cyb
        div_value = div_shares * nav_div
        equity_rows.append(dict(
            date=date, ratio=ratio, cyb=cyb_idx, div=div_idx, phase=phase,
            cash=cash, cyb_value=cyb_value, div_value=div_value,
            total=cash + cyb_value + div_value,
        ))

    equity = pd.DataFrame(equity_rows)
    # 补齐已结束轮次的红利阶段盈亏
    for k in range(1, len(rounds)):
        prev = rounds[k - 1]
        if prev["div_out_capital"] is not None:
            prev["div_pnl"] = prev["div_out_capital"] - prev["div_in_capital"]
    last = rounds[-1]
    if last["div_out_capital"] is not None:
        last["div_pnl"] = last["div_out_capital"] - last["div_in_capital"]
    else:
        last_div_value = equity["div_value"].iloc[-1]
        last["div_pnl"] = last_div_value - last["div_in_capital"]
    for rd in rounds:
        rd["cyb_pnl"] = rd["cyb_proceeds"] - rd["cyb_invested"]
        rd["total_pnl"] = rd["cyb_pnl"] + rd.get("div_pnl", 0.0)

    metrics = _metrics(equity, p["init_capital"])
    trades_df = pd.DataFrame(trades)
    state = dict(
        phase=phase,
        ratio=float(equity["ratio"].iloc[-1]),
        cyb=float(equity["cyb"].iloc[-1]),
        last_date=str(equity["date"].iloc[-1]),
        dca_shares=dca_shares,
        grid_lots=[dict(level=l["level"], buy_idx=l["buy_idx"], date=l["date"], shares=l["shares"], cost=l["cost"]) for l in grid_lots],
        level_state={float(lv): ("持仓" if any(abs(l["level"] - lv) < 1e-6 for l in grid_lots)
                                else ("已跌破" if equity["cyb"].iloc[-1] <= lv else "待命"))
                     for lv in levels},
        cash=float(cash),
        pool_dca=float(pool_dca),
        pool_grid=float(pool_grid),
        div_shares=float(div_shares),
        dca_unit=float(dca_unit),
        grid_slot=float(grid_slot),
        round_no=cur_round["no"],
        levels=levels,
        params=p,
    )
    return Result(equity=equity, trades=trades_df, rounds=rounds, metrics=metrics, state=state)


def buy_and_hold(df, col):
    """基准：满仓单只资产的净值曲线（初始资金归一）。"""
    series = df[col] / df[col].iloc[0]
    return series * DEFAULT_PARAMS["init_capital"]
