# -*- coding: utf-8 -*-
"""校准备用分母指数的阈值。

原策略分母 = 中证红利 000922（聚宽账号无数据权限）。
本脚本对比两个免费候选分母：
  - 000015 上证红利指数（同量级，干净）
  - 510880 红利ETF（聚宽一定有数据，前复权口径）
与原比值 cyb/000922 的关系，算出等效阈值 (0.40/0.60/0.70 -> ?)，
并检验信号区间重合度。
"""
import json
import os
import time
import urllib.request

import numpy as np
import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
BEGIN, END = "20150101", "20261231"

ORIG = [0.40, 0.60, 0.70]  # 原策略在 cyb/000922 上的阈值


def _get_json(url):
    headers = {"User-Agent": "Mozilla/5.0"}
    last = None
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers=headers)
            return json.load(urllib.request.urlopen(req, timeout=20))
        except Exception as e:
            last = e
            time.sleep(1.0)
    raise last


def fetch_kline(secid, fqt=0):
    url = (
        "https://push2his.eastmoney.com/api/qt/stock/kline/get?"
        f"secid={secid}&fields1=f1,f2,f3&fields2=f51,f53&klt=101&fqt={fqt}"
        f"&beg={BEGIN}&end={END}&lmt=10000"
    )
    data = _get_json(url)["data"]
    rows = [line.split(",") for line in data["klines"]]
    df = pd.DataFrame(rows, columns=["date", "close"])
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    return df.dropna().sort_values("date").reset_index(drop=True)


def jaccard(a, b):
    a, b = set(a), set(b)
    if not a and not b:
        return 1.0
    return len(a & b) / max(len(a | b), 1)


def _best_threshold(new, orig, t, op):
    """在 new 上搜索使与 orig  regime 重合最高的阈值。
    op='<'：regime = orig < t；求 new 的阈值使 {new<T} 与 {orig<t} Jaccard 最大。
    op='>'：同理 orig > t。
    同时返回分位数匹配阈值作参考。
    """
    if op == "<":
        a_mask = orig < t
        target_p = a_mask.mean()
        cand = np.quantile(new, np.linspace(max(target_p - 0.08, 0.001),
                                            min(target_p + 0.08, 0.999), 80))
    else:
        a_mask = orig > t
        target_p = a_mask.mean()
        cand = np.quantile(new, np.linspace(max(1 - target_p - 0.08, 0.001),
                                            min(1 - target_p + 0.08, 0.999), 80))
    a_idx = np.where(a_mask)[0]
    best_j, best_t = -1.0, None
    for c in cand:
        if op == "<":
            b_idx = np.where(new < c)[0]
        else:
            b_idx = np.where(new > c)[0]
        j = jaccard(a_idx, b_idx)
        if j > best_j:
            best_j, best_t = j, float(c)
    return best_t, best_j, float(target_p)


def analyze(name, cyb, denom, denom_name):
    """cyb/denom 相对于原 cyb/000922 的等效阈值与信号重合度（分位数匹配 + 搜索最优）。"""
    df = pd.DataFrame({"date": cyb["date"], "cyb": cyb["close"].values,
                       "orig": cyb["orig"].values, "denom": denom.values})
    df = df[df["denom"] > 0].reset_index(drop=True)
    df["new"] = df["cyb"] / df["denom"]
    new = df["new"].values
    orig = df["orig"].values

    corr = df["new"].pct_change().corr(df["orig"].pct_change())

    print(f"\n=== {name}（分母 {denom_name}）===")
    print(f"样本区间 {df['date'].iloc[0]} ~ {df['date'].iloc[-1]}，共 {len(df)} 日")
    print(f"比值 中位数={df['new'].median():.4f}  均值={df['new'].mean():.4f}  "
          f"最小={df['new'].min():.4f}  最大={df['new'].max():.4f}")
    print(f"与原比值日收益相关系数 = {corr:.4f}")

    eq = {}
    for t in ORIG:
        op = "<" if t < 0.5 else ">"
        bt, bj, tp = _best_threshold(new, orig, t, op)
        eq[t] = bt
        side = "低(建仓)" if op == "<" else "高(止盈)"
        print(f"  阈值 {t} ({side}): 原区间占比={tp:.3f}  "
              f"新等效阈值={bt:.4f}  区间Jaccard={bj:.3f}")

    def streak_starts(series, thr, op="<", n=5):
        cond = series < thr if op == "<" else series > thr
        out, run = [], 0
        for i, c in enumerate(cond):
            run = run + 1 if c else 0
            if run == n:
                out.append(i)
        return out

    a = streak_starts(orig, ORIG[0], "<")
    b = streak_starts(new, eq[ORIG[0]], "<")
    print(f"  连续5日<低阈值 信号首日: 原{len(a)}次 / 新{len(b)}次 / Jaccard={jaccard(a, b):.3f}")
    a = streak_starts(orig, ORIG[1], ">")
    b = streak_starts(new, eq[ORIG[1]], ">")
    print(f"  连续5日>{ORIG[1]}(停止) 信号首日: 原{len(a)}次 / 新{len(b)}次 / Jaccard={jaccard(a, b):.3f}")
    a = streak_starts(orig, ORIG[2], ">")
    b = streak_starts(new, eq[ORIG[2]], ">")
    print(f"  连续5日>高阈值 信号首日: 原{len(a)}次 / 新{len(b)}次 / Jaccard={jaccard(a, b):.3f}")

    print(f"  >>> 采用阈值：r_low={eq[ORIG[0]]:.4f}  r_stop={eq[ORIG[1]]:.4f}  "
          f"r_high={eq[ORIG[2]]:.4f}")
    return dict(name=name, eq=eq, corr=corr)


def main():
    base = pd.read_csv(os.path.join(DATA_DIR, "daily.csv"))
    cyb = base[["date", "cyb"]].rename(columns={"cyb": "close"}).copy()
    cyb["orig"] = base["cyb"].values / base["div"].values  # cyb / 000922

    # 候选 1：上证红利指数 000015（secid 1.000015）
    d015 = fetch_kline("1.000015", fqt=0).rename(columns={"close": "d015"})
    m1 = cyb.merge(d015, on="date", how="inner")
    analyze("上证红利指数 000015", m1, m1["d015"], "000015.XSHG")

    # 候选 2：红利ETF 510880（前复权 fqt=1，避免分红除息跳空）
    d880 = fetch_kline("1.510880", fqt=1).rename(columns={"close": "d880"})
    m2 = cyb.merge(d880, on="date", how="inner")
    analyze("红利ETF 510880(前复权)", m2, m2["d880"], "510880.XSHG")


if __name__ == "__main__":
    main()
