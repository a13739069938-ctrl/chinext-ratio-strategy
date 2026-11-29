# -*- coding: utf-8 -*-
"""原「红利比定投」策略：独立回测、导出交易明细、查看最近信号。

不包含 2150 点网格，资金全部用于原策略的每日定投。
历史样本收益最高不代表未来最优，本脚本只负责复现规则与历史结果。

用法：
    python original_strategy.py
    python original_strategy.py --refresh
    python original_strategy.py --start 2016-09-26 --capital 100000
"""
import argparse
import os

import pandas as pd

import engine
from fetch_data import build_dataset

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "data", "daily.csv")
OUTPUT_DIR = os.path.join(BASE_DIR, "results", "original_strategy")

# 关闭网格后，engine.py 就是原策略：100% 资金按红利比信号定投和轮动。
ORIGINAL_PARAMS = dict(
    use_dca=True,
    use_grid=False,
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
    print("原策略：红利比定投（无网格）")
    print(f"回测区间：{start} ~ {result.equity['date'].iloc[-1]}")
    print(f"期末资产：¥{m['final']:,.2f}")
    print(f"总收益率：{m['total_return'] * 100:+.2f}%")
    print(f"年化收益：{m['cagr'] * 100:.2f}%")
    print(f"最大回撤：{m['mdd'] * 100:.2f}%")
    print(f"夏普比率：{m['sharpe']:.2f}    卡玛比率：{m['calmar']:.2f}")
    print(f"交易记录：{len(result.trades)} 条")

    print("\n分轮结果：")
    for rd in result.rounds:
        if rd["no"] == 0:
            continue
        clear_date = rd["clear"] or "持有中"
        print(
            f"  第{rd['no']}轮 {rd['start']} ~ {clear_date}："
            f"创业板盈亏 {rd['cyb_pnl']:+,.0f}，"
            f"红利阶段盈亏 {rd.get('div_pnl', 0):+,.0f}，"
            f"合计 {rd['total_pnl']:+,.0f}"
        )

    signals = result.trades[result.trades["操作"] != "定投买入"]
    if not signals.empty:
        last = signals.iloc[-1]
        print(f"\n最近关键信号：{last['日期']}｜{last['操作']}｜红利比 {last['红利比']:.4f}")

    state = result.state
    if state["phase"] == "DIV":
        action = "持有中证红利，等待红利比连续 5 日低于 0.40"
    else:
        action = "处于创业板轮次，按最近关键信号及每日定投规则执行"
    print(f"回测期末状态：{action}")


def main():
    parser = argparse.ArgumentParser(description="原红利比定投策略回测")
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

    params = dict(ORIGINAL_PARAMS, init_capital=args.capital)
    result = engine.run_backtest(df, params)
    export_result(result)
    print_summary(result, args.start)
    print(f"\n明细已导出：{OUTPUT_DIR}")


if __name__ == "__main__":
    main()
