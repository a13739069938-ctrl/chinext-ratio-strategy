# -*- coding: utf-8 -*-
"""实时行情数据层：东方财富接口 + 历史红利比加载 + 短时缓存。"""
import json
import os
import time
import urllib.request

import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# secid 映射：0 = 深市，1 = 沪市
CYB_INDEX = "0.399006"   # 创业板指
DIV_INDEX = "1.000922"   # 中证红利
CYB_ETF = "0.159915"     # 创业板ETF（易方达）

_CACHE = {}              # secid -> (timestamp, data)
CACHE_TTL = 5.0          # 实时数据缓存秒数，避免前端轮询打爆接口


def _fetch(secid):
    url = ("https://push2.eastmoney.com/api/qt/stock/get?"
           f"secid={secid}&fields=f43,f44,f45,f46,f57,f58,f60,f169,f170&invt=2&fltt=2")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return json.load(urllib.request.urlopen(req, timeout=8))["data"]


def get_realtime(secid, use_cache=True):
    """取实时行情。失败时返回过期缓存并标记 stale。"""
    now = time.time()
    if use_cache:
        hit = _CACHE.get(secid)
        if hit and now - hit[0] < CACHE_TTL:
            return hit[1]

    last_err = None
    for _ in range(3):
        try:
            d = _fetch(secid)

            def _num(key):
                v = d.get(key)
                if v in (None, "-", ""):
                    return None
                return float(v)

            data = dict(
                code=d.get("f57"),
                name=d.get("f58"),
                price=_num("f43"),
                prev_close=_num("f60"),
                open=_num("f46"),
                high=_num("f44"),
                low=_num("f45"),
                change=_num("f169"),
                change_pct=_num("f170"),
                stale=False,
            )
            _CACHE[secid] = (now, data)
            return data
        except Exception as e:
            last_err = e
            time.sleep(0.8)

    hit = _CACHE.get(secid)
    if hit:
        stale = dict(hit[1])
        stale["stale"] = True
        return stale
    raise last_err


def get_ratio_realtime():
    """实时红利比 = 创业板指 / 中证红利。"""
    cyb = get_realtime(CYB_INDEX)
    div = get_realtime(DIV_INDEX)
    ratio = None
    if cyb.get("price") and div.get("price") and div["price"] > 0:
        ratio = cyb["price"] / div["price"]
    return dict(
        ratio=ratio,
        cyb=cyb.get("price"),
        div=div.get("price"),
        cyb_name=cyb.get("name"),
        div_name=div.get("name"),
        cyb_pct=cyb.get("change_pct"),
        div_pct=div.get("change_pct"),
        stale=cyb.get("stale") or div.get("stale"),
        time=time.strftime("%Y-%m-%d %H:%M:%S"),
    )


def get_etf_realtime():
    """创业板ETF 实时价（用于模拟成交价）。"""
    return get_realtime(CYB_ETF)


def load_ratio_history():
    """从 data/daily.csv 加载历史红利比。返回 [{date, ratio, cyb, div}, ...]。"""
    path = os.path.join(DATA_DIR, "daily.csv")
    if not os.path.exists(path):
        return []
    df = pd.read_csv(path)
    df = df[["date", "cyb", "div", "ratio"]].copy()
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    return df.to_dict("records")


if __name__ == "__main__":
    print(json.dumps(get_ratio_realtime(), ensure_ascii=False, indent=2))
    print("历史行数:", len(load_ratio_history()))
