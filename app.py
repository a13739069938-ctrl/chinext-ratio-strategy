# -*- coding: utf-8 -*-
"""实时模拟实盘展示站 —— Flask 后端。

功能：
  - 托管前端单页（templates/index.html）
  - REST API：dashboard / trades / equity / ratio / trigger
  - 内置线程调度器：每个交易日 14:50 自动执行一次 run_daily；启动时若当日已过
    执行时间且尚未执行则补跑一次。

依赖：flask、pandas（均随环境预装）；无 apscheduler 等额外依赖，便于本机直接运行。
"""
import os
import threading
import time
from datetime import datetime

from flask import Flask, jsonify, render_template

import live_data
from live_engine import LiveEngine

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "live.db")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

# ===== 可配置参数 =====
INIT_CAPITAL = 100000.0          # 初始资金（元），从 0 开始模拟
TRADE_HOUR = 14                  # 每日执行交易的小时
TRADE_MINUTE = 50                # 每日执行交易的分钟
HOST = "0.0.0.0"
PORT = 5001   # 5000 已被本机其它程序占用，改用 5001

app = Flask(__name__, template_folder=TEMPLATES_DIR)
engine = LiveEngine(DB_PATH, init_capital=INIT_CAPITAL)

# ===== 后台行情缓存 =====
# 东方财富接口偶发较慢（数秒~十余秒）。用独立线程持续刷新缓存，
# 让所有 API 请求直接读缓存、毫秒级返回，避免前端轮询被阻塞。
QUOTE = {"ratio": None, "etf": None, "updated": None}
QUOTE_LOCK = threading.Lock()
QUOTE_REFRESH = 8.0   # 行情刷新间隔（秒）


def _quote_feeder():
    while True:
        try:
            r = live_data.get_ratio_realtime()
            e = live_data.get_etf_realtime()
            with QUOTE_LOCK:
                QUOTE["ratio"] = r
                QUOTE["etf"] = e
                QUOTE["updated"] = time.time()
        except Exception as ex:  # noqa: BLE001
            print("[quote] 刷新失败:", ex)
        time.sleep(QUOTE_REFRESH)


def cached_ratio():
    with QUOTE_LOCK:
        return QUOTE["ratio"]


def cached_etf():
    with QUOTE_LOCK:
        return QUOTE["etf"]


def is_trading_day(d=None):
    """简易交易日判断：周一至周五。节假日可后续接入交易日历精确化。"""
    d = d or datetime.now()
    return d.weekday() < 5


def _run_if_due():
    """若今天是交易日、已到/过执行时间且尚未执行，则执行一次。"""
    now = datetime.now()
    if not is_trading_day(now):
        return False
    due = (now.hour > TRADE_HOUR
           or (now.hour == TRADE_HOUR and now.minute >= TRADE_MINUTE))
    if not due:
        return False
    if engine.state.get("last_date") == now.strftime("%Y-%m-%d"):
        return False
    return engine.run_daily()


def _scheduler_loop():
    """后台线程：每 20 秒检查一次，到点触发；启动时先补判一次。"""
    try:
        _run_if_due()
    except Exception as e:  # noqa: BLE001
        print("[scheduler] 启动补判出错:", e)
    while True:
        try:
            now = datetime.now()
            if (is_trading_day(now)
                    and now.hour == TRADE_HOUR
                    and now.minute == TRADE_MINUTE):
                res = _run_if_due()
                if res:
                    print(f"[scheduler] {now:%H:%M} 自动执行:", res)
                time.sleep(61)  # 跳过本分钟，防止重复触发
            else:
                time.sleep(20)
        except Exception as e:  # noqa: BLE001
            print("[scheduler] 运行出错:", e)
            time.sleep(30)


# ---------- 路由 ----------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/dashboard")
def api_dashboard():
    # 只读后台缓存，绝不阻塞请求；缓存未就绪时 ratio=None，前端显示"加载中"并轮询刷新
    return jsonify(engine.snapshot(
        ratio=cached_ratio(), etf=cached_etf(), fetch=False))


@app.route("/api/trades")
def api_trades():
    return jsonify(engine.get_trades(200))


@app.route("/api/equity")
def api_equity():
    return jsonify(engine.get_equity())


@app.route("/api/ratio")
def api_ratio():
    """红利比图表数据：历史曲线 + 实时点 + 阈值 + 买卖点标记。"""
    hist = live_data.load_ratio_history()
    r = cached_ratio()  # 只读缓存，不阻塞；未就绪时 realtime=None，前端仅渲染历史曲线
    s = engine.state
    trades = [
        dict(t) for t in engine.get_trades(200)
        if t.get("ratio") is not None and t.get("date")
    ]
    return jsonify(dict(
        history=hist,
        realtime=r,
        today=datetime.now().strftime("%Y-%m-%d"),
        thresholds=dict(
            r_low=s["r_low"], r_stop=s["r_stop"],
            r_high=s["r_high"], confirm=s["confirm"],
        ),
        trades=trades,
    ))


_trigger_lock = threading.Lock()
_trigger_running = False


@app.route("/api/trigger")
def api_trigger():
    """手动触发一次每日交易（调试/补单用）。后台执行，避免请求被慢行情阻塞。"""
    global _trigger_running
    acquired = _trigger_lock.acquire(blocking=False)
    if not acquired:
        return jsonify(dict(triggered=False, reason="已有一次触发正在执行，请稍后"))
    if _trigger_running:
        _trigger_lock.release()
        return jsonify(dict(triggered=False, reason="正在执行中，请稍后刷新"))
    _trigger_running = True
    _trigger_lock.release()

    def _run():
        global _trigger_running
        try:
            res = engine.run_daily(force=True)
            print("[trigger] 手动执行:", res)
        except Exception as ex:  # noqa: BLE001
            print("[trigger] 执行出错:", ex)
        finally:
            _trigger_running = False

    threading.Thread(target=_run, daemon=True, name="manual-trigger").start()
    return jsonify(dict(triggered=True, reason="已在后台执行，行情较慢时请稍候刷新页面查看结果"))


def _start_scheduler():
    t = threading.Thread(target=_scheduler_loop, daemon=True, name="trade-scheduler")
    t.start()
    return t


def _start_quote_feeder():
    t = threading.Thread(target=_quote_feeder, daemon=True, name="quote-feeder")
    t.start()
    # 预热缓存：最多等 10 秒，让首页打开时即有数据；超时则直接启动，后台继续刷
    for _ in range(20):
        if cached_ratio() is not None:
            break
        time.sleep(0.5)
    return t


if __name__ == "__main__":
    _start_quote_feeder()
    _start_scheduler()
    print("=" * 56)
    print("  实时模拟实盘站 已启动")
    print(f"  初始资金   : {INIT_CAPITAL:,.0f} 元")
    print(f"  数据库     : {DB_PATH}")
    print(f"  交易标的   : 创业板 ETF 159915")
    print(f"  红利比口径 : 创业板指 399006 / 中证红利 000922")
    print(f"  每日执行   : 交易日 {TRADE_HOUR:02d}:{TRADE_MINUTE:02d}")
    print(f"  浏览器打开 : http://localhost:{PORT}")
    print("=" * 56)
    app.run(host=HOST, port=PORT, debug=False, use_reloader=False)
