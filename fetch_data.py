# -*- coding: utf-8 -*-
"""抓取回测数据：创业板指 / 中证红利指数日收盘，以及对应场外基金的复权净值。

数据口径：
- 指数：东方财富行情接口，不复权收盘价，用于计算红利比信号与网格点位。
- 基金：天天基金历史净值，用累计净值还原日收益并复利成"复权净值"（分红再投入口径），
  作为实际成交价格，贴近原策略页面（001593 天弘创业板ETF联接C / 161907 万家中证红利ETF联接A）。
"""
import json
import os
import re
import time
import urllib.request

import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
BEGIN, END = "20150101", "20261231"


def _get_json(url, referer=None):
    headers = {"User-Agent": "Mozilla/5.0"}
    if referer:
        headers["Referer"] = referer
    last_err = None
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers=headers)
            return json.load(urllib.request.urlopen(req, timeout=20))
        except Exception as exc:  # 网络抖动重试
            last_err = exc
            time.sleep(1.0)
    raise last_err


def fetch_index(secid):
    url = (
        "https://push2his.eastmoney.com/api/qt/stock/kline/get?"
        f"secid={secid}&fields1=f1,f2,f3&fields2=f51,f53&klt=101&fqt=0&beg={BEGIN}&end={END}&lmt=10000"
    )
    data = _get_json(url)["data"]
    rows = [line.split(",") for line in data["klines"]]
    df = pd.DataFrame(rows, columns=["date", "close"])
    df["close"] = df["close"].astype(float)
    return df.sort_values("date").reset_index(drop=True)


def fetch_fund_nav(code):
    """返回 date / adj，adj 为分红再投入口径的复权净值。

    数据来自天天基金 pingzhongdata 脚本里的累计净值序列（一次请求拿全历史），
    再用累计净值的日收益复利成复权净值，等价于"分红再投入"。
    """
    url = f"https://fund.eastmoney.com/pingzhongdata/{code}.js"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    text = urllib.request.urlopen(req, timeout=25).read().decode("utf-8")
    matched = re.search(r"var Data_ACWorthTrend\s*=\s*(\[.*?\]);", text)
    if not matched:
        raise RuntimeError(f"{code} 未取到累计净值序列")
    rows = json.loads(matched.group(1))
    df = pd.DataFrame(rows, columns=["ts", "acc"])
    # 时间戳是北京时间零点，按 UTC 存储，需 +8 小时还原成交易日
    df["date"] = (
        pd.to_datetime(df["ts"], unit="ms", utc=True) + pd.Timedelta(hours=8)
    ).dt.strftime("%Y-%m-%d")
    df["acc"] = pd.to_numeric(df["acc"], errors="coerce")
    df = df.dropna().drop_duplicates("date").sort_values("date").reset_index(drop=True)
    df["adj"] = (df["acc"] / df["acc"].shift(1)).fillna(1.0).cumprod()
    return df[["date", "adj"]]


def build_dataset():
    os.makedirs(DATA_DIR, exist_ok=True)
    cyb = fetch_index("0.399006").rename(columns={"close": "cyb"})
    div = fetch_index("1.000922").rename(columns={"close": "div"})
    nav_cyb = fetch_fund_nav("001593").rename(columns={"adj": "nav_cyb"})[["date", "nav_cyb"]]
    nav_div = fetch_fund_nav("161907").rename(columns={"adj": "nav_div"})[["date", "nav_div"]]

    df = cyb.merge(div, on="date", how="inner")
    df = df.merge(nav_cyb, on="date", how="inner").merge(nav_div, on="date", how="inner")
    df = df[df["cyb"] > 0].reset_index(drop=True)
    df["ratio"] = df["cyb"] / df["div"]

    df.to_csv(os.path.join(DATA_DIR, "daily.csv"), index=False)
    return df


if __name__ == "__main__":
    frame = build_dataset()
    print(f"数据区间 {frame['date'].iloc[0]} ~ {frame['date'].iloc[-1]}，共 {len(frame)} 个交易日")
    print(frame.tail(3).to_string(index=False))
