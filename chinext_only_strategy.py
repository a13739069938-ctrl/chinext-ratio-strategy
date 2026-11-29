# -*- coding: utf-8 -*-
"""纯创业板红利比定投策略：只交易创业板，不购买红利资产。

中证红利指数只用于计算红利比信号；退出创业板后持有现金，等待下一轮。

规则：
  1. 红利比连续 5 日 < 0.40：开启轮次，单份 = 轮次开始时总资产 / 500，每日买一份。
  2. 红利比连续 5 日 > 0.60：停止买入，已有持仓不动。
  3. 红利比连续 5 日 > 0.70：卖出一半创业板持仓。
  4. 随后红利比连续 5 日 < 0.70：清仓创业板，持有现金。

用法：
    python chinext_only_strategy.py
    python chinext_only_strategy.py --refresh
    python chinext_only_strategy.py --start 2016-09-26 --capital 100000
"""
import argparse
import os

import pandas as pd

import engine
from fetch_data import build_dataset

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "data", "daily.csv")
OUTPUT_DIR = os.path.join(BASE_DIR, "results", "chinext_only")

STRATEGY_PARAMS = dict(
    use_dca=True,
    use_grid=False,
    use_div_asset=False,
    grid_share=0.0,
    confirm=5,
    r_low=0.40,
    r_stop=0.60,
    r_high=0.70,
    dca_units=500,
)


def load_data(refresh=False):
    if refresh or not os.path.exists(DATA_FILE):
        return build_dataset()
    return pd.read_csv(DATA_FILE)


def export_result(result):
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    result.equity.to_csv(os.path.join(OUTPUT_DIR, "equity.csv"), index=False)
    result.trades.to_csv(os.path.join(OUTPUT_DIR, "trades.csv"), index=False)
    rounds = pd.DataFrame([r for r in result.rounds if r["no"] > 0])
    rounds.to_csv(os.path.join(OUTPUT_DIR, "rounds.csv"), index=False)


def print_summary(result, start):
    m = result.metrics
    print("=" * 64)
    print("纯创业板策略：红利比信号 + 每日定投 + 空仓等待")
    print(f"回测区间：{start} ~ {result.equity['date'].iloc[-1]}")
    print(f"期末资产：¥{m['final']:,.2f}")
    print(f"总收益率：{m['total_return'] * 100:+.2f}%")
    print(f"年化收益：{m['cagr'] * 100:.2f}%")
    print(f"最大回撤：{m['mdd'] * 100:.2f}%")
    print(f"夏普比率：{m['sharpe']:.2f}    卡玛比率：{m['calmar']:.2f}")

    print("\n分轮结果：")
    for rd in result.rounds:
        if rd["no"] == 0:
            continue
        print(
            f"  第{rd['no']}轮 {rd['start']} ~ {rd['clear'] or '持有中'}："
            f"创业板盈亏 {rd['cyb_pnl']:+,.0f}，本轮合计 {rd['total_pnl']:+,.0f}"
        )

    signals = result.trades[result.trades["操作"] != "定投买入"]
    if not signals.empty:
        last = signals.iloc[-1]
        print(f"\n最近关键信号：{last['日期']}｜{last['操作']}｜红利比 {last['红利比']:.4f}")

    if result.state["phase"] == "DIV":
        print("回测期末状态：持有现金，等待红利比连续 5 日低于 0.40")
    else:
        print("回测期末状态：处于创业板轮次，按最近信号和定投规则执行")


def main():
    parser = argparse.ArgumentParser(description="只交易创业板的红利比定投策略")
    parser.add_argument("--refresh", action="store_true", help="重新抓取最新数据")
    parser.add_argument("--start", default="2016-09-26", help="回测开始日期，YYYY-MM-DD")
    parser.add_argument("--capital", type=float, default=100000.0, help="初始资金")
    args = parser.parse_args()
    if args.capital <= 0:
        parser.error("--capital 必须大于 0")

    df = load_data(args.refresh)
    df = df[df["date"] >= args.start].reset_index(drop=True)
    if df.empty:
        parser.error("回测开始日期晚于数据最后日期")

    params = dict(STRATEGY_PARAMS, init_capital=args.capital)
    result = engine.run_backtest(df, params)
    export_result(result)
    print_summary(result, args.start)
    print(f"\n明细已导出：{OUTPUT_DIR}")


if __name__ == "__main__":
    main()
