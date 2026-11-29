# -*- coding: utf-8 -*-
"""运行策略对比、参数敏感性，并生成自包含 HTML 报告。

用法：python report.py
输出：results/report.html、results/results.json
"""
import json
import os

import numpy as np
import pandas as pd

import engine

START = "2016-09-26"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "results")
USER_PARAMS = dict()  # 用户选定：网格占 60%、每 50 点 11 档、单格 +15% 止盈


def load_data():
    df = pd.read_csv(os.path.join(BASE_DIR, "data", "daily.csv"))
    return df[df["date"] >= START].reset_index(drop=True)


def buy_hold(df, col):
    return df[col] / df[col].iloc[0] * engine.DEFAULT_PARAMS["init_capital"]


# ---------------------------------------------------------------- SVG 图表
def chart(dates, series, width=940, height=330, y_fmt="{:.0f}", bands=None):
    """简易折线图：series = [(名称, 数值列表, 颜色)]。"""
    n = len(dates)
    step = max(1, n // 700)
    idxs = list(range(0, n, step))
    if idxs[-1] != n - 1:
        idxs.append(n - 1)
    lo = min(min(s[1][i] for i in idxs) for s in series)
    hi = max(max(s[1][i] for i in idxs) for s in series)
    span = hi - lo or 1.0
    lo -= span * 0.06
    hi += span * 0.08
    left, right, top, bottom = 62, 16, 16, 30
    w, h = width - left - right, height - top - bottom

    def px(i):
        return left + (i / (n - 1)) * w

    def py(v):
        return top + (1 - (v - lo) / (hi - lo)) * h

    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img">']
    for t in range(5):
        val = lo + (hi - lo) * t / 4
        y = py(val)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" class="grid"/>')
        parts.append(f'<text x="{left - 8}" y="{y + 4:.1f}" class="axis" text-anchor="end">{y_fmt.format(val)}</text>')

    if bands:
        for s, e in bands:
            parts.append(
                f'<rect x="{px(s):.1f}" y="{top}" width="{max(px(e) - px(s), 1):.1f}" height="{h}" class="band"/>'
            )

    for label, values, color in series:
        pts = " ".join(f"{px(i):.1f},{py(values[i]):.1f}" for i in idxs)
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.9"/>')

    for k, i in enumerate([0, n // 2, n - 1]):
        anchor = ["start", "middle", "end"][k]
        parts.append(
            f'<text x="{px(i):.1f}" y="{height - 8}" class="axis" text-anchor="{anchor}">{dates[i][:7]}</text>'
        )
    parts.append("</svg>")

    legend = "".join(
        f'<span class="lg"><i style="background:{c}"></i>{lbl}</span>' for lbl, _, c in series
    )
    return f'<div class="chart">{"".join(parts)}</div><div class="legend">{legend}</div>'


def phase_bands(equity):
    bands, start_i = [], None
    for i, ph in enumerate(equity["phase"]):
        if ph == "CYB" and start_i is None:
            start_i = i
        elif ph != "CYB" and start_i is not None:
            bands.append((start_i, i))
            start_i = None
    if start_i is not None:
        bands.append((start_i, len(equity) - 1))
    return bands


# ---------------------------------------------------------------- 统计
def grid_stats(result):
    trades = result.trades
    buys = trades[trades["操作"] == "网格买入"].copy()
    tps = trades[trades["操作"] == "网格止盈"].copy()
    if buys.empty:
        return dict(levels=0, buys=0, tps=0, win=0.0, avg_hold=0.0, pnl=0.0, deployed=0.0, rows=[])
    rows = []
    for lv in sorted(buys["档位"].dropna().unique(), reverse=True):
        b = buys[buys["档位"] == lv]
        t = tps[tps["档位"] == lv]
        rows.append(dict(
            level=float(lv), buys=len(b), tps=len(t),
            avg_hold=float(t["持有天数"].mean()) if len(t) else 0.0,
            pnl=float(t["盈亏"].sum()) if len(t) else 0.0,
            amount=float(b["金额"].sum()),
        ))
    return dict(
        levels=len(rows), buys=len(buys), tps=len(tps),
        win=float((tps["盈亏"] > 0).mean() * 100) if len(tps) else 0.0,
        avg_hold=float(tps["持有天数"].mean()) if len(tps) else 0.0,
        pnl=float(tps["盈亏"].sum()), deployed=float(buys["金额"].sum()), rows=rows,
    )


def run_all(df):
    results = {}
    results["原策略"] = engine.run_backtest(df, dict(use_grid=False, grid_share=0.0))
    results["综合策略"] = engine.run_backtest(df, USER_PARAMS)
    results["推荐B"] = engine.run_backtest(df, dict(grid_share=0.20, grid_tp=0.60))
    results["推荐C"] = engine.run_backtest(df, dict(grid_share=0.20, grid_tp=9.99))
    results["推荐A"] = engine.run_backtest(df, dict(grid_share=0.30, grid_tp=0.30, grid_levels=21))
    results["纯网格"] = engine.run_backtest(df, dict(grid_share=1.0, grid_tp=0.15))
    return results


def sensitivity(df):
    rows = []
    for share in [0.0, 0.2, 0.4, 0.6, 0.8]:
        for tp in [0.15, 0.30, 0.60, 9.99]:
            m = engine.run_backtest(df, dict(grid_share=share, grid_tp=tp)).metrics
            rows.append(dict(share=share, tp=tp, total=m["total_return"], cagr=m["cagr"],
                             mdd=m["mdd"], sharpe=m["sharpe"]))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- HTML
CSS = """
:root{--bg:#0f1115;--panel:#171a21;--line:#262b36;--txt:#e6e8ee;--dim:#8d95a6;
--up:#e05c5c;--down:#3fa96a;--acc:#5b8cff;--gold:#e0a44a;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);
font:14px/1.6 -apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:36px 22px 64px}
h1{font-size:26px;margin:0 0 6px;letter-spacing:.5px}
h2{font-size:17px;margin:36px 0 14px;padding-left:10px;border-left:3px solid var(--acc)}
h3{font-size:14px;margin:20px 0 8px;color:var(--dim);font-weight:600;letter-spacing:.4px}
.sub{color:var(--dim);font-size:13px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px 18px}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.grid4{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.kpi .k{font-size:12px;color:var(--dim);letter-spacing:.4px}
.kpi .v{font-size:22px;font-weight:600;margin-top:4px;font-variant-numeric:tabular-nums}
.kpi .s{font-size:12px;color:var(--dim);margin-top:2px}
.pos{color:var(--up)}.neg{color:var(--down)}
table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:7px 9px;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--dim);font-weight:500;font-size:12px}
td:first-child,th:first-child{text-align:left}
tr:hover td{background:#1c202a}
.chart{margin-top:6px}
.gridline,.grid{stroke:var(--line);stroke-width:1}
.axis{fill:var(--dim);font-size:11px}
.band{fill:#5b8cff;opacity:.07}
.legend{display:flex;gap:18px;flex-wrap:wrap;margin-top:6px;font-size:12px;color:var(--dim)}
.lg i{display:inline-block;width:14px;height:3px;margin-right:6px;vertical-align:middle;border-radius:2px}
.note{color:var(--dim);font-size:12.5px;margin-top:10px}
ul{padding-left:20px;margin:8px 0}
li{margin:5px 0}
.tag{display:inline-block;padding:1px 8px;border-radius:99px;font-size:12px;
border:1px solid var(--line);color:var(--dim);margin-left:6px}
.verdict{border-left:3px solid var(--gold)}
.verdict b{color:var(--gold)}
.scroll{max-height:420px;overflow:auto;border:1px solid var(--line);border-radius:10px}
.warn{color:var(--gold)}
footer{margin-top:44px;color:var(--dim);font-size:12px;border-top:1px solid var(--line);padding-top:14px}
code{background:#1e2330;padding:1px 6px;border-radius:4px;font-size:12.5px}
"""


def money(v):
    return f"¥{v:,.0f}"


def pct(v, digits=1):
    return f"{v * 100:+.{digits}f}%"


def build_html(df, results, sens):
    eq = results["综合策略"].equity
    base = results["原策略"].metrics
    user = results["综合策略"].metrics
    cyb_bh = buy_hold(df, "nav_cyb")
    div_bh = buy_hold(df, "nav_div")
    dates = eq["date"].tolist()

    def bh_metrics(values):
        s = pd.Series(values)
        ret = s.iloc[-1] / s.iloc[0] - 1
        years = (pd.Timestamp(dates[-1]) - pd.Timestamp(dates[0])).days / 365.25
        mdd = (s / s.cummax() - 1).min()
        daily = s.pct_change().dropna()
        return dict(ret=ret, cagr=(1 + ret) ** (1 / years) - 1, mdd=mdd,
                    sharpe=daily.mean() / daily.std() * np.sqrt(252))

    cyb_m = bh_metrics(cyb_bh.values.tolist())
    div_m = bh_metrics(div_bh.values.tolist())
    gs = grid_stats(results["综合策略"])
    gs_b = grid_stats(results["推荐B"])

    def cash_ratio_by_round(result):
        out = []
        for rd in result.rounds[1:]:
            seg = result.equity[
                (result.equity["date"] >= rd["start"])
                & (result.equity["date"] <= (rd["clear"] or "9999-12-31"))
            ]
            out.append(float((seg["cash"] / seg["total"]).mean() * 100) if len(seg) else 0.0)
        return out

    cash_user = cash_ratio_by_round(results["综合策略"])
    cash_base = cash_ratio_by_round(results["原策略"])
    base_cyb_pnl = sum(rd["cyb_pnl"] for rd in results["原策略"].rounds)
    user_cyb_pnl = sum(rd["cyb_pnl"] for rd in results["综合策略"].rounds)

    # 对比表
    compare = [
        ("原策略 · 红利比定投", base),
        ("综合策略 · 60%网格+15%止盈（你的方案）", user),
        ("推荐B · 20%网格+60%止盈", results["推荐B"].metrics),
        ("推荐C · 20%网格不止盈", results["推荐C"].metrics),
        ("推荐A · 30%网格+21档+30%止盈", results["推荐A"].metrics),
        ("纯网格建仓（替代定投）", results["纯网格"].metrics),
    ]
    bh_rows = [("创业板指基金 001593 买入持有", cyb_m), ("中证红利基金 161907 买入持有", div_m)]

    rows_html = ""
    best = max(m["total_return"] for _, m in compare)
    for name, m in compare:
        cls = "pos" if m["total_return"] > 0 else "neg"
        mark = ' <span class="tag">最优</span>' if abs(m["total_return"] - best) < 1e-9 else ""
        rows_html += (
            f"<tr><td>{name}{mark}</td><td class='{cls}'>{pct(m['total_return'])}</td>"
            f"<td>{m['cagr']*100:.2f}%</td><td class='neg'>{m['mdd']*100:.1f}%</td>"
            f"<td>{m['sharpe']:.2f}</td><td>{m['calmar']:.2f}</td>"
            f"<td>{money(m['final'])}</td></tr>"
        )
    for name, m in bh_rows:
        rows_html += (
            f"<tr><td>{name}</td><td class='{'pos' if m['ret']>0 else 'neg'}'>{pct(m['ret'])}</td>"
            f"<td>{m['cagr']*100:.2f}%</td><td class='neg'>{m['mdd']*100:.1f}%</td>"
            f"<td>{m['sharpe']:.2f}</td><td>—</td><td>{money(engine.DEFAULT_PARAMS['init_capital']*(1+m['ret']))}</td></tr>"
        )

    # 曲线
    norm = lambda s: [v / s[0] for v in s]
    curve = chart(
        dates,
        [
            ("综合策略", norm(eq["total"].tolist()), "#5b8cff"),
            ("原策略", norm(results["原策略"].equity["total"].tolist()), "#e0a44a"),
            ("创业板买入持有", norm(cyb_bh.tolist()), "#8d95a6"),
            ("红利买入持有", norm(div_bh.tolist()), "#3fa96a"),
        ],
        y_fmt="{:.1f}x",
        bands=phase_bands(eq),
    )
    dd = (eq["total"] / eq["total"].cummax() - 1).tolist()
    dd_base = (results["原策略"].equity["total"] / results["原策略"].equity["total"].cummax() - 1).tolist()
    dd_chart = chart(
        dates,
        [("综合策略", dd, "#5b8cff"), ("原策略", dd_base, "#e0a44a")],
        height=240, y_fmt="{:.0%}",
    )

    # 分轮明细
    round_rows = ""
    for rd in results["综合策略"].rounds:
        if rd["no"] == 0:
            continue
        round_rows += (
            f"<tr><td>第{rd['no']}轮</td><td>{rd['start']}</td><td>{rd['stop'] or '—'}</td>"
            f"<td>{rd['half'] or '—'}</td><td>{rd['clear'] or '持有中'}</td>"
            f"<td>{money(rd['cyb_invested'])}</td>"
            f"<td class='{'pos' if rd['cyb_pnl']>=0 else 'neg'}'>{rd['cyb_pnl']:+,.0f}</td>"
            f"<td class='{'pos' if rd.get('div_pnl',0)>=0 else 'neg'}'>{rd.get('div_pnl',0):+,.0f}</td>"
            f"<td class='{'pos' if rd['total_pnl']>=0 else 'neg'}'>{rd['total_pnl']:+,.0f}</td></tr>"
        )

    # 档位统计
    level_rows = ""
    for r in gs["rows"]:
        level_rows += (
            f"<tr><td>{r['level']:.0f} 点</td><td>{r['buys']}</td><td>{r['tps']}</td>"
            f"<td>{r['avg_hold']:.0f} 天</td><td>{money(r['amount'])}</td>"
            f"<td class='{'pos' if r['pnl']>=0 else 'neg'}'>{r['pnl']:+,.0f}</td></tr>"
        )

    # 敏感性表
    def sens_table(share_list, tp_list):
        out = '<table><tr><th>网格占比 \\ 止盈阈值</th>' + "".join(
            f"<th>{'不止盈' if tp > 1 else f'{tp*100:.0f}%'}</th>" for tp in tp_list) + "</tr>"
        for share in share_list:
            out += f"<tr><td>{share*100:.0f}%</td>"
            for tp in tp_list:
                row = sens[(sens["share"] == share) & (np.isclose(sens["tp"], tp))].iloc[0]
                out += f"<td>{row['total']*100:.0f}%</td>"
            out += "</tr>"
        return out + "</table>"

    sens_html = sens_table([0.0, 0.2, 0.4, 0.6, 0.8], [0.15, 0.30, 0.60, 9.99])

    # 当前状态
    st = results["综合策略"].state
    total_now = eq["total"].iloc[-1]
    last = df.iloc[-1]
    nxt_round = total_now
    slot = nxt_round * 0.6 / 11
    levels_txt = " / ".join(f"{2150 - i*50:.0f}" for i in range(11))

    # 关键交易（网格）
    gt = results["综合策略"].trades
    grid_rows = ""
    for _, t in gt[gt["操作"].isin(["网格买入", "网格止盈"])].tail(24).iterrows():
        pnl_txt = "" if pd.isna(t["盈亏"]) else f"{t['盈亏']:+,.0f}"
        pnl_cls = "pos" if pd.notna(t["盈亏"]) and t["盈亏"] > 0 else ""
        amt_cls = "pos" if t["操作"] == "网格止盈" else ""
        grid_rows += (
            f"<tr><td>{t['日期']}</td><td>{t['操作']}</td><td>{t['档位']:.0f} 点</td>"
            f"<td>{t['创业板指']:.0f}</td><td>{t['红利比']:.4f}</td>"
            f"<td class='{amt_cls}'>{money(t['金额'])}</td>"
            f"<td class='{pnl_cls}'>{pnl_txt}</td></tr>"
        )

    gap = (user["total_return"] - base["total_return"]) * 100

    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>创业板综合策略 · 红利比定投 + 2150 点网格</title>
<style>{CSS}</style></head><body><div class="wrap">

<h1>创业板综合策略：红利比定投 + 2150 点以下网格</h1>
<div class="sub">回测区间 {dates[0]} ~ {dates[-1]}（{len(df)} 个交易日） · 初始资金 ¥100,000 ·
信号用创业板指 399006 ÷ 中证红利 000922，成交用场外基金复权净值（001593 / 161907）</div>

<h2>一、结论先说</h2>
<div class="card verdict">
<ul>
<li><b>你的方案不是"亏"，是"用收益换回撤"。</b>总收益 <b>{pct(user['total_return'])}</b>，
原策略 <b>{pct(base['total_return'])}</b>，少 <b>{abs(gap):.0f} 个百分点</b>；
但最大回撤从 {base['mdd']*100:.1f}% 收窄到 <b>{user['mdd']*100:.1f}%</b>，夏普 {user['sharpe']:.2f} vs {base['sharpe']:.2f} 基本打平。
代价是 11 年少赚约 {money(base['final'] - user['final'])}。</li>
<li><b>根因一：钱没投出去。</b>轮次内平均现金占比 <b>{cash_user[0]:.0f}% / {cash_user[1]:.0f}%</b>
（原策略 {cash_base[0]:.0f}% / {cash_base[1]:.0f}%）。60% 的资金被锁定在"等 2150 以下档位"上，
而"同一档只持一份"意味着 11 档全打满也只用了 60% 的这一层，其余时间全是空转。</li>
<li><b>根因二：单格止盈把趋势仓卖飞。</b>网格 37 笔买入、37 笔止盈，全部按 +15% 成交
（累计 {money(gs['pnl'])}，平均持有 {gs['avg_hold']:.0f} 天）——每一笔都赚钱，
但同期创业板段总盈亏从 {money(base_cyb_pnl)} 降到 {money(user_cyb_pnl)}。
单格赚的是"一格 15%"，丢的是"一整段趋势"。</li>
<li><b>根因三：档位深度不够。</b>11 档只覆盖 2150→1650，
而 2018 年最低 1205、2024 年最低 1531，跌破 1650 之后<b>一个档位都没有</b>，
最便宜的筹码反而买不到。</li>
<li><b>怎么改：</b>保留"分批低吸 + 单份止盈"，把网格占比压到 <b>20%</b>、止盈抬到 <b>60%</b>
→ {pct(results['推荐B'].metrics['total_return'])}（回撤 {results['推荐B'].metrics['mdd']*100:.1f}%）；
或 30% 网格 + 21 档 + 30% 止盈 → {pct(results['推荐A'].metrics['total_return'])} 但夏普 {results['推荐A'].metrics['sharpe']:.2f} 最高。
把网格当唯一建仓方式（纯网格）只有 <b>{pct(results['纯网格'].metrics['total_return'])}</b>，不可行。</li>
</ul>
</div>

<h2>二、关键指标</h2>
<div class="grid4">
  <div class="card kpi"><div class="k">综合策略总收益</div>
    <div class="v {'pos' if user['total_return']>0 else 'neg'}">{pct(user['total_return'])}</div>
    <div class="s">原策略 {pct(base['total_return'])}</div></div>
  <div class="card kpi"><div class="k">年化收益</div>
    <div class="v">{user['cagr']*100:.2f}%</div>
    <div class="s">原策略 {base['cagr']*100:.2f}%</div></div>
  <div class="card kpi"><div class="k">最大回撤</div>
    <div class="v neg">{user['mdd']*100:.1f}%</div>
    <div class="s">原策略 {base['mdd']*100:.1f}%</div></div>
  <div class="card kpi"><div class="k">夏普 / 卡玛</div>
    <div class="v">{user['sharpe']:.2f} / {user['calmar']:.2f}</div>
    <div class="s">原策略 {base['sharpe']:.2f} / {base['calmar']:.2f}</div></div>
</div>

<h3>净值曲线（对数直观比较，起点 = 1.0）</h3>
{curve}
<div class="note">浅蓝色竖带为"创业板轮次"（持有创业板资产的区间）。原策略在 2016-2026 的 11 年里只做了两轮：
2017-07 → 2021-02、2023-09 → 2026-07，其余时间都躺在中证红利里。</div>

<h3>回撤曲线</h3>
{dd_chart}

<h2>三、方案对比</h2>
<div class="card" style="padding:6px 10px">
<table>
<tr><th>方案</th><th>总收益</th><th>年化</th><th>最大回撤</th><th>夏普</th><th>卡玛</th><th>期末资产</th></tr>
{rows_html}
</table>
</div>
<div class="note">"推荐 A/B/C" 是在同一份数据上把网格占比、止盈阈值、档位数量做了不同组合，用来定位"哪一步在拖后腿"。
所有方案共用同一套红利比信号与退出规则，只有建仓层的网格参数不同；不计申赎费与滑点。</div>

<h2>四、参数敏感性：网格占比 × 单格止盈阈值</h2>
<div class="card" style="padding:6px 10px">
{sens_html}
</div>
<div class="note">行 = 网格资金占本轮资金比例（0% 即完全等价于原策略），列 = 单格止盈阈值（"不止盈"= 只在红利比 0.7 信号时退出）。
方向很稳定：<b>占比越高越拖累，止盈越早越拖累</b>。这不是单一参数的偶然，而是"卖出后必须回落一格才回补"的结构性问题。</div>

<h2>五、分轮明细（你的方案）</h2>
<div class="card" style="padding:6px 10px">
<table>
<tr><th>轮次</th><th>定投开始</th><th>停止定投</th><th>止盈一半</th><th>清仓</th><th>累计买入</th>
<th>创业板盈亏</th><th>红利阶段盈亏</th><th>本轮合计</th></tr>
{round_rows}
</table>
</div>

<h2>六、网格层到底做了什么</h2>
<div class="grid3">
  <div class="card kpi"><div class="k">网格买入次数</div><div class="v">{gs['buys']}</div>
    <div class="s">累计投入 {money(gs['deployed'])}</div></div>
  <div class="card kpi"><div class="k">网格止盈次数</div><div class="v">{gs['tps']}</div>
    <div class="s">胜率 {gs['win']:.0f}% · 平均持有 {gs['avg_hold']:.0f} 天</div></div>
  <div class="card kpi"><div class="k">止盈累计盈亏</div>
    <div class="v {'pos' if gs['pnl']>=0 else 'neg'}">{gs['pnl']:+,.0f}</div>
    <div class="s">同期原策略创业板段盈亏 {base_cyb_pnl:+,.0f}</div></div>
</div>

<h3>各档位表现</h3>
<div class="card" style="padding:6px 10px">
<table><tr><th>档位</th><th>买入次数</th><th>止盈次数</th><th>平均持有</th><th>累计买入额</th><th>止盈盈亏</th></tr>
{level_rows}</table>
</div>
<div class="note">胜率 100% 是规则使然（不到 +15% 不卖），不代表策略赚钱：真正决定收益的是"同一笔钱在整段趋势里能拿多久"。
档位只铺到 1650，两轮的最低点 1205 / 1531 都在这之下，所以最便宜的区间始终没有买入。</div>

<h3>最近的网格成交</h3>
<div class="scroll"><table>
<tr><th>日期</th><th>操作</th><th>档位</th><th>创业板指</th><th>红利比</th><th>金额</th><th>盈亏</th></tr>
{grid_rows}
</table></div>

<h2>七、策略规则（可直接照做）</h2>
<div class="card">
<h3>0. 资金与标的</h3>
<ul>
<li>信号：<code>红利比 = 创业板指(399006) ÷ 中证红利(000922)</code>，每日收盘后计算，连续 <b>5 个交易日</b>满足条件才算数，动作在确认当日收盘执行。</li>
<li>成交：创业板 <b>001593</b>（天弘创业板ETF联接C）、红利 <b>161907</b>（万家中证红利ETF联接A）。</li>
<li>本轮资金 = 进入本轮时账户全部资产。分成 <b>定投池 40%</b> + <b>网格池 60%</b>。</li>
</ul>
<h3>1. 定投层（40%）</h3>
<ul>
<li>红利比连续 5 日 &lt; 0.40 → 清空红利，单份 = 本轮资金 × 40% ÷ 500，每个交易日买一份。</li>
<li>红利比连续 5 日 &gt; 0.60 → 停止买入（定投池剩余资金就地不动，直到本轮结束）。</li>
</ul>
<h3>2. 网格层（60%，只在 2150 以下工作）</h3>
<ul>
<li>档位：<b>{levels_txt}</b>，共 11 档，每档金额 = 本轮资金 × 60% ÷ 11。</li>
<li>触发：某档已待命、且当日收盘价 <b>下穿</b>该档 → 买入一份。同一档同时只持一份。</li>
<li>止盈：该份对应的创业板指 <b>+15%</b> → 卖出这一份（用基金净值成交，不看点位）。</li>
<li>回补：卖出后该档重新待命，价格再次下穿该档时再买入一份（卖出后不追高）。</li>
<li>本轮开始时指数已在某档下方 → 该档不追买，等它跌下来才买。</li>
</ul>
<h3>3. 退出层（两条硬规则）</h3>
<ul>
<li>红利比连续 5 日 &gt; 0.70 → <b>卖出一半</b>创业板持仓（定投仓与网格仓按比例各卖一半），网格档位全部作废。</li>
<li>随后红利比连续 5 日 &lt; 0.70 → <b>清仓</b>剩余创业板，全部资金买入中证红利，回到第 1 步等待。</li>
</ul>
</div>

<h2>八、当前状态（{st['last_date']} 收盘）</h2>
<div class="grid3">
  <div class="card kpi"><div class="k">红利比</div><div class="v">{last['ratio']:.4f}</div>
    <div class="s">定投线 0.40 · 停止线 0.60 · 止盈线 0.70</div></div>
  <div class="card kpi"><div class="k">创业板指</div><div class="v">{last['cyb']:,.0f}</div>
    <div class="s">网格首档 2150，当前{'在网格区之上' if last['cyb']>2150 else '已进入网格区'}</div></div>
  <div class="card kpi"><div class="k">阶段</div><div class="v">{'持有红利' if st['phase']=='DIV' else '持有创业板'}</div>
    <div class="s">等待红利比连续 5 日 &lt; 0.40 开启新一轮</div></div>
</div>
<div class="note">按回测期末资产 {money(total_now)} 估算：进入下一轮时定投单份约 {money(total_now*0.4/500)}／日，
网格单档约 {money(slot)}／档（11 档）。指数要跌穿 2150 网格才开始工作，现在还需下跌
{max((last['cyb']-2150)/last['cyb']*100, 0):.1f}%。</div>

<h2>九、风险与局限</h2>
<div class="card">
<ul>
<li><b>样本只有两轮。</b>2016-2026 只包含两次"创业板轮次"，任何参数排名都可能只是这两个样本的偶然，不能当作未来预期。</li>
<li><b>2150 是绝对点位。</b>指数成分与盈利在变，固定点位会随时间失效；更稳健的做法是把它换成"分位数"（如创业板指 10 年 20% 分位）或全收益口径。</li>
<li><b>未计费用。</b>场外基金申赎费、销售服务费、跟踪误差都会吃掉一部分收益，换手越高影响越大——网格方案换手显著高于原策略。</li>
<li><b>"单格止盈"有内在缺陷。</b>卖出后必须回落一格才回补，等于在上涨中持续减仓；这是本样本跑输的结构性原因，不是参数没调好。</li>
<li><b>数据口径。</b>信号用指数、成交用基金复权净值（分红再投入），两者跟踪误差会让实盘与回测有偏差；每日定投按收盘净值成交是理想化假设。</li>
</ul>
</div>

<footer>
数据：东方财富行情接口（创业板指 399006、中证红利 000922，不复权收盘）+ 天天基金净值（001593、161907，累计净值还原复权）。
回测：本地引擎 engine.py，报告生成：report.py。历史回测不代表未来表现。
</footer>
</div></body></html>"""
    return html


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    df = load_data()
    results = run_all(df)
    sens = sensitivity(df)

    html = build_html(df, results, sens)
    with open(os.path.join(OUT_DIR, "report.html"), "w", encoding="utf-8") as fh:
        fh.write(html)

    dump = {name: {"metrics": r.metrics, "rounds": r.rounds} for name, r in results.items()}
    with open(os.path.join(OUT_DIR, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(dump, fh, ensure_ascii=False, indent=2, default=float)

    for name, r in results.items():
        m = r.metrics
        print("%-8s 收益%8.1f%% CAGR%6.2f%% MDD%6.1f%% 夏普%5.2f 期末%9.0f" % (
            name, m["total_return"] * 100, m["cagr"] * 100, m["mdd"] * 100, m["sharpe"], m["final"]))
    print("报告已生成：results/report.html")


if __name__ == "__main__":
    main()
