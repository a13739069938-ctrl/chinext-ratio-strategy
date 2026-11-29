# -*- coding: utf-8 -*-
"""回测对比：原分母 000922 vs 备用分母 000015（校准阈值），均为纯创业板版本。"""
import os
import urllib.request, json, time
import numpy as np
import pandas as pd

import engine

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
BEGIN, END = "20150101", "20261231"


def fetch_kline(secid, fqt=0):
    url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get?"
           f"secid={secid}&fields1=f1,f2,f3&fields2=f51,f53&klt=101&fqt={fqt}"
           f"&beg={BEGIN}&end={END}&lmt=10000")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = json.load(urllib.request.urlopen(req, timeout=20))["data"]
    rows = [line.split(",") for line in data["klines"]]
    df = pd.DataFrame(rows, columns=["date", "close"])
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    return df.dropna().sort_values("date").reset_index(drop=True)


def show(tag, res):
    m = res.metrics
    print(f"{tag:28s}  总收益={m['total_return']*100:7.2f}%  年化={m['cagr']*100:6.2f}%  "
          f"最大回撤={m['mdd']*100:7.2f}%  夏普={m['sharpe']:.3f}  期末={m['final']:.0f}")


def main():
    base = pd.read_csv(os.path.join(DATA_DIR, "daily.csv"))
    d015 = fetch_kline("1.000015", fqt=0).rename(columns={"close": "div015"})
    d880 = fetch_kline("1.510880", fqt=1).rename(columns={"close": "div880"})
    df = base.merge(d015, on="date", how="inner").merge(d880, on="date", how="inner").reset_index(drop=True)

    # 原：cyb / 000922，阈值 0.40 / 0.60 / 0.70
    orig = df.copy()
    orig["ratio"] = orig["cyb"] / orig["div"]
    r1 = engine.run_backtest(orig, dict(use_grid=False, use_div_asset=False, grid_share=0.0,
                                         r_low=0.40, r_stop=0.60, r_high=0.70))

    # 备用：cyb / 000015，校准阈值
    alt = df.copy()
    alt["ratio"] = alt["cyb"] / alt["div015"]
    LOW, STOP, HIGH = 0.6975, 1.0740, 1.2427
    r2 = engine.run_backtest(alt, dict(use_grid=False, use_div_asset=False, grid_share=0.0,
                                        r_low=LOW, r_stop=STOP, r_high=HIGH))

    # 兜底：cyb / 510880(前复权)，校准阈值
    alt3 = df.copy()
    alt3["ratio"] = alt3["cyb"] / alt3["div880"]
    L3, S3, H3 = 941.6145, 1393.1446, 1623.7803
    r3 = engine.run_backtest(alt3, dict(use_grid=False, use_div_asset=False, grid_share=0.0,
                                         r_low=L3, r_stop=S3, r_high=H3))

    print(f"回测区间 {df['date'].iloc[0]} ~ {df['date'].iloc[-1]}（纯创业板，空仓持币）")
    show("原 000922 阈值0.40/0.60/0.70", r1)
    show(f"备 000015 阈值{LOW}/{STOP}/{HIGH}", r2)
    show(f"兜 510880 阈值{L3:.1f}/{S3:.1f}/{H3:.1f}", r3)


if __name__ == "__main__":
    main()
