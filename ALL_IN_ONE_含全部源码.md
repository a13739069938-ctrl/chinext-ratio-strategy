# 红利比策略 · 创业板实时模拟实盘站 —— 项目说明书

> 本文件是交给其他 AI / 其他开发者接手用的完整说明。建议先读「一、项目是什么」，再按「五、怎么跑」启动。
> 所有代码均为纯 Python 3.9 + 原生 HTML/JS，无框架依赖（除 Flask），无编译步骤。

---

## 一、项目是什么

本项目是一个**个人量化策略的完整闭环**，包含两个部分：

| 部分 | 作用 | 入口 |
|---|---|---|
| **A. 策略回测研究** | 用 2015 年至今的历史日线，验证"红利比"信号的有效性，产出净值曲线、分轮明细、绩效指标 | `chinext_only_strategy.py` |
| **B. 实时模拟实盘网站** | 在本地起一个网页，从 0 资金开始，每天 14:50 用**实时行情**执行同一套策略，页面实时展示账户、信号、交易记录和红利比走势图 | `run.bat` → `app.py` |

**核心思想**：用「创业板指 ÷ 中证红利」的比值（下称**红利比**）判断当前市场是偏成长还是偏价值。红利比极低时（成长被极度压制）分批买入创业板，等红利比冲高时逐步止盈，回到现金等待下一轮。

**本次实盘口径**：标的用 **创业板 ETF 159915**，信号分母用 **中证红利 000922**。

---

## 二、策略规则（这是整个项目的核心，改动请先看这里）

### 2.1 红利比的定义

```
红利比 = 创业板指(399006) 收盘/实时点位 ÷ 中证红利(000922) 收盘/实时点位
```

- 比值走低 → 创业板相对红利便宜（成长股被冷落）
- 比值走高 → 创业板相对红利昂贵（成长股被追捧）

历史上该比值大致在 **0.30 ~ 1.30** 区间波动，当前（2026-11）约 **0.4457**。

### 2.2 四步状态机

| 步骤 | 触发条件 | 动作 |
|---|---|---|
| ① 建仓 | 红利比**连续 5 个交易日 < 0.40** | 开启新一轮，锁定本轮资金 = 当前全部现金；单份金额 = 本轮资金 ÷ 500 |
| ② 定投 | 处于轮次内且未停止买入 | **每天买入 1 份**（即 500 个交易日投完一轮） |
| ③ 停买 | 红利比**连续 5 日 > 0.60** | 停止定投，已持仓不动 |
| ④ 减半 | 红利比**连续 5 日 > 0.70** | 卖出**一半**持仓，落袋为安 |
| ⑤ 清仓 | 减半后，红利比**连续 5 日 < 0.70** | 全部卖出，回到空仓，等待下一轮 ① |

> 用"连续 N 日"而不是"当日突破"，是为了过滤单日噪音（参数 `confirm=5` 可调）。

### 2.3 参数表

| 参数 | 值 | 含义 | 对应代码 |
|---|---|---|---|
| `r_low` | 0.40 | 建仓阈值 | `live_engine.PARAMS` |
| `r_stop` | 0.60 | 停止买入阈值 | 同上 |
| `r_high` | 0.70 | 减半 / 清仓阈值 | 同上 |
| `confirm` | 5 | 连续确认天数 | 同上 |
| `dca_units` | 500 | 一轮拆成多少份定投 | 同上 |
| `INIT_CAPITAL` | 100000 | 初始资金（元） | `app.py` 顶部 |

### 2.4 为什么只交易创业板、不用红利资产

原策略是"创业板 + 红利"双资产轮动（清仓创业板后买入中证红利吃股息），回测收益更高（见第四节）。但本项目刻意采用**纯创业板 + 空仓等待**版本，原因：

1. 逻辑更简单，只有一条主线，便于实时实盘核对；
2. 交易标的只用一只 ETF（159915），不用同时维护两个标的的持仓；
3. **中证红利在本项目里只做"信号分母"，不做持仓**——所以 000922 只需要能取到点位即可。

如需切换回双资产轮动，把 `live_engine.py` 的 `step()` 中"清仓后买入红利"分支补上即可（`engine.py` 里有完整实现可抄）。

---

## 三、回测结果（纯创业板版，即网站所用逻辑）

区间 2016-09-26 ~ 2026-11-27，初始 10 万，零手续费：

| 指标 | 数值 |
|---|---|
| 期末资产 | ¥366,101.54 |
| 累计收益 | **+266.10%** |
| 年化收益 | 13.68% |
| 最大回撤 | -19.27% |
| 完整轮次 | 2 轮 |
| 定投买入次数 | 1000 次 |
| 关键动作 | 开轮 2 次、停买 2 次、减半 2 次、清仓 2 次 |

对照实验（同一段数据，`results/results.json`）：

| 策略变体 | 累计收益 | 年化 | 最大回撤 | 夏普 |
|---|---|---|---|---|
| **原策略**（创业板+红利轮动+网格） | +442.74% | 18.10% | -19.27% | 1.01 |
| 推荐C | +433.59% | 17.90% | -20.24% | 1.00 |
| 推荐B | +406.22% | 17.29% | -20.24% | 1.01 |
| **纯创业板（本项目）** | **+266.10%** | **13.68%** | **-19.27%** | — |
| 纯网格 | +39.23% | 3.31% | -17.58% | 0.54 |

结论：纯创业板版牺牲了一部分收益（少赚约 176 个百分点），换来更简单的可执行性；回撤与原策略基本一致。**这是有意的取舍，不是实现缺陷。**

---

## 四、文件清单与职责

```
ChiNext_package/
├── run.bat                     ← 双击启动网站（Windows）
├── app.py                      ← Flask 后端：REST API + 定时交易 + 后台行情缓存
├── live_engine.py              ← 实时模拟引擎：状态机 + SQLite 持久化
├── live_data.py                ← 行情层：东方财富实时接口 + 历史红利比加载
├── templates/index.html        ← 前端单页：账户卡片 / 信号面板 / 交易表 / ECharts 图表
│
├── engine.py                   ← 回测核心（纯函数式状态机，被下面几个脚本复用）
├── chinext_only_strategy.py    ← 【网站所用法】纯创业板策略回测，产出 results/chinext_only
├── original_strategy.py        ← 原策略（双资产+网格）回测
├── compare_alt.py              ← 多策略变体横向对比，产出 results/results.json
├── calibrate_alt.py            ← 阈值分位数标定（换分母时重新算阈值用）
├── fetch_data.py               ← 历史日线抓取，产出 data/daily.csv
├── report.py                   ← 生成 results/report.html 可视化报告
├── joinquant_chinext_only.py   ← 聚宽（JoinQuant）平台版策略代码
│
├── data/daily.csv              ← 历史日线（2015-07 ~ 2026-11，2768 行）
├── data/live.db                ← 【运行时自动生成】实时站的状态库，首次运行才创建
├── results/                    ← 回测产出（净值、交易明细、分轮、报告）
└── docs/设计文档_实时模拟站.md   ← 网站架构设计与实施计划
```

**状态机在两处各有一份实现**，这是有意的：
- `engine.py`：回测用，按天遍历历史，纯函数、无副作用；
- `live_engine.py`：实盘用，同样的规则 + SQLite 落盘 + 实时价驱动。

改策略规则时**两个文件都要同步改**，否则回测和实盘会不一致。这是本项目最主要的维护风险点。

---

## 五、怎么跑

### 5.1 环境

- Windows（已在 Windows 10/11 + PowerShell 5 验证）
- Python 3.9
- 依赖：`flask`、`pandas`、`numpy`

```bat
python -m pip install flask pandas numpy
```

> 注意：本机曾出现 Python 3.9 的 pip 因代理配置无法访问 PyPI。若安装失败，用国内镜像：
> `python -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple flask`

### 5.2 启动网站

双击 `run.bat`，或命令行：

```bat
python app.py
```

然后浏览器打开 **http://localhost:5001**

> **端口是 5001 不是 5000**。本机 5000 已被另一个程序占用，代码里已改为 5001（`app.py` 的 `PORT` 常量）。换机器可自行改回。

### 5.3 跑回测

```bat
python chinext_only_strategy.py                  :: 纯创业板版（网站逻辑）
python chinext_only_strategy.py --refresh        :: 先抓最新数据再回测
python chinext_only_strategy.py --capital 50000  :: 改初始资金
python original_strategy.py                      :: 原策略（双资产+网格）
python compare_alt.py                            :: 生成多策略对比
python report.py                                 :: 生成 HTML 报告
```

---

## 六、网站架构说明

### 6.1 三个后台线程

`app.py` 启动后会拉起 3 个 daemon 线程，这是理解本项目的关键：

| 线程 | 作用 | 间隔 |
|---|---|---|
| `quote-feeder` | 持续调用东方财富接口，把实时行情写进内存缓存 `QUOTE` | 8 秒 |
| `trade-scheduler` | 检查是否交易日 14:50，到点调用 `engine.run_daily()` | 20 秒轮询 |
| `manual-trigger` | 页面「手动触发」按钮的临时线程 | 按需 |

**为什么要有 `quote-feeder`**：东方财富接口实测响应 5~15 秒（网络抖动大）。如果每个 HTTP 请求都同步去拉行情，前端 10 秒轮询会堆积、页面直接卡死。改成后台线程常驻刷新缓存后，所有 API 响应降到 **0.01 秒**。

**所以：所有 API 都只读缓存，绝不联网。** 缓存没热起来时返回 `ratio=null`，前端显示"加载中"，10 秒后自动补上。这是有意设计，不要"优化"成请求内实时拉取。

### 6.2 API 列表

| 接口 | 返回 |
|---|---|
| `GET /` | 前端页面 |
| `GET /api/dashboard` | 账户概览 + 信号状态 + 实时红利比 + 下一步提示（前端每 10s 轮询） |
| `GET /api/ratio` | 历史红利比曲线（2768 点）+ 实时点 + 三条阈值 + 买卖点标记 |
| `GET /api/trades` | 最近 200 条交易记录 |
| `GET /api/equity` | 每日净值快照（用于净值曲线） |
| `GET /api/trigger` | 手动触发一次交易（**后台异步执行**，立即返回，不阻塞） |

### 6.3 数据库结构（`data/live.db`，SQLite）

```sql
kv(key TEXT PRIMARY KEY, value TEXT)        -- key='state'，整个状态机 JSON 存一行
trades(id, date, round_no, action, ratio, cyb, div, nav, amount, shares, pnl, note)
equity(id, date UNIQUE, ratio, cyb, div, phase, cash, position_value, total)
```

设计要点：
- **单行 JSON 存全部状态**，天然支持字段扩展，不需要 migrations；
- `equity.date` 唯一 + `INSERT OR REPLACE`，同一天重复执行只更新不重复插；
- 所有 DB 操作被 `threading.Lock` 保护（Flask 多线程 + 调度线程并发访问）。

### 6.4 交易时点与幂等

- 每天 **14:50** 执行一次（对应原策略"收盘价成交"的口径，避免盘中反复触发）；
- `run_daily()` 会检查 `state.last_date == 今天`，已执行过就跳过；
- 启动时会补判一次：如果今天是交易日、已过 14:50 且今天没执行过，立刻补跑。所以**电脑关机错过 14:50 也没关系，开机启动就自动补上**。

### 6.5 数据源

东方财富公开接口（无需 key）：

```
https://push2.eastmoney.com/api/qt/stock/get
  ?secid={secid}&fields=f43,f44,f45,f46,f57,f58,f60,f169,f170&invt=2&fltt=2
```

| 标的 | secid |
|---|---|
| 创业板指 | `0.399006` |
| 中证红利 | `1.000922` |
| 创业板 ETF 159915 | `0.159915` |

字段：`f43`=最新价、`f60`=昨收、`f46`=开、`f44`=高、`f45`=低、`f169`=涨跌额、`f170`=涨跌幅、`f57`=代码、`f58`=名称。
`invt=2&fltt=2` 必须带上，它让接口直接返回带小数位的真实价格（否则是放大 1000 倍的整数）。

失败处理：3 次重试 → 返回上一次缓存并标记 `stale=True`（页面显示"数据延迟"）。

---

## 七、踩过的坑（重要，别重复踩）

1. **聚宽（JoinQuant）取不到 000922**：本机聚宽账号对中证红利无数据权限，`attribute_history` 和 `get_price` 都返回空，但 `get_security_info` 又认这个代码。所以 `joinquant_chinext_only.py` 里做了分母自动探测（000922 → 000015 上证红利），并为 000015 重新标定了阈值 `0.6975 / 1.0740 / 1.2427`（用分位数对齐原阈值）。**但自建网站不用管这事——东方财富能正常返回 000922，网站一律用 000922 + 原始阈值 0.40/0.60/0.70，不要加降级逻辑。**
2. **聚宽 `get_current_data()[index].last_price` 返回 None**：指数拿不到实时价，必须用 `attribute_history`。
3. **聚宽 `get_price(avoid_future_data=True)` 盘中取当日收盘会抛异常**，且不会自动回退到前一交易日。要用 `context.previous_date` 作 `end_date`。
4. **聚宽没有 `get_trade_days` 函数**：写回退逻辑时不能依赖它。
5. **APScheduler 装不上**：本机 Python 3.9 的 pip 代理/SSL 有问题，装不了新包。所以定时器改用标准库 `threading` 自己写循环，行为等价、零依赖。**不要为了"优雅"把调度器换回 APScheduler，那样在这台机器上直接跑不起来。**
6. **端口 5000 被占用**：本机有另一个程序（`nasdaq_live_simulator.py`）占着 5000，所以网站固定用 5001。
7. **`snapshot()` 缓存未就绪时崩溃**：早期版本在 `fetch=False` 且缓存为空时对 `None` 调 `.get()` 抛 `AttributeError`，导致重启后前几秒 `/api/dashboard` 全部 500。现已用 `r = r or {}` / `etf = etf or {}` 兜底。**任何新增的取行情代码都要考虑 None 的情况。**

---

## 八、前端说明

- 单文件 `templates/index.html`，无构建步骤，用 CDN 引入 ECharts 5.4.3（staticfile → bootcdn → jsdelivr 三重兜底）。
- 布局：顶部 6 张账户卡片 → 中部左「信号面板」（大号红利比 + 4 条连续天数进度条 + 下一步提示）→ 中部右「交易记录表」→ 底部「红利比走势图」（历史曲线 + 实时点 + 3 条阈值线 + 买卖点气泡）→ 「账户净值曲线」。
- 轮询：`/api/dashboard` 和 `/api/ratio` 每 10 秒，`/api/trades` 和 `/api/equity` 每 30 秒。
- 深色主题，颜色变量集中在 `:root`，改配色只改那里。

---

## 九、给接手方（尤其是 AI）的建议

1. **先读代码再改**：`live_engine.py` 的 `step()` 是全部业务逻辑的核心，`app.py` 是胶水层。不要先动前端。
2. **改策略规则要同步两处**：`engine.py`（回测）和 `live_engine.py`（实盘）。改完必须重跑回测核对指标是否变化。
3. **不要把 API 改成请求内联网**：见 6.1，会直接卡死页面。
4. **不要动 `data/live.db` 的既有状态**：它是真实运行记录。要重置只能停服后删库重来（会丢失历史交易记录）。
5. **验证方式**：`python -m py_compile app.py live_engine.py live_data.py` → 启动 → 打开 `http://localhost:5001` → 调 `/api/trigger` 看 `trades` 是否新增 → 重启看状态是否保留。
6. **可扩展方向**（按价值排序）：
   - 接入精确交易日历（现在只按周一~周五判断，节假日不开盘但 ratio 不变，不会误交易，只是会多记一条 flat 净值）；
   - 页面加"重置账户"按钮；
   - 支持多策略并行（再开一个 db + 一套参数）；
   - 邮件/微信通知每次成交。

---

## 十、风险与免责

- 本项目是**模拟盘**，不接券商，不产生真实交易。所有成交价用实时价近似，未计手续费、印花税、冲击成本和 ETF 折溢价。
- 阈值 0.40/0.60/0.70 是基于 2016-2026 历史数据选的，**存在过拟合风险**，市场结构变化后可能失效。
- 回测收益不代表未来。本项目仅用于策略研究与技术演示，**不构成任何投资建议**。
- 东方财富接口为非官方公开接口，可能变更字段、限流或失效。生产使用请自备稳定数据源。

---

*文档生成日期：2026-11-29*


---

# 附录：全部源码
> 以下为项目全部源码，按运行时依赖顺序排列。目录结构与职责见正文第四节。

## run.bat

**职责**：Windows 一键启动脚本

```bat
@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo   红利比策略 · 实时模拟实盘站 启动器
echo ============================================
echo.

echo [1/2] 检查依赖 flask ...
python -c "import flask" 2>nul
if errorlevel 1 (
    echo   flask 未安装，尝试安装（可能需要联网）...
    python -m pip install flask
    if errorlevel 1 (
        echo   [警告] flask 安装失败，请手动执行: python -m pip install flask
    )
) else (
    echo   flask 已就绪
)
echo.

echo [2/2] 启动 Web 服务 ...
echo.
echo   --------------------------------------------------
echo   浏览器打开:  http://localhost:5001
echo   交易标的  :  创业板 ETF 159915
echo   红利比口径:  创业板指 399006 / 中证红利 000922
echo   每日执行  :  交易日 14:50 自动触发
echo   关闭本窗口即停止服务
echo   --------------------------------------------------
echo.

python app.py

echo.
echo 服务已退出。
pause

```

## app.py

**职责**：Flask 后端：REST API + 定时交易 + 后台行情缓存

```python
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

```

## live_engine.py

**职责**：实时模拟引擎：状态机 + SQLite 持久化

```python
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

```

## live_data.py

**职责**：行情层：东方财富实时接口 + 历史红利比加载

```python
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

```

## templates/index.html

**职责**：前端单页：账户/信号/交易表/ECharts 图表

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>红利比策略 · 实时模拟实盘</title>
<style>
  :root{
    --bg:#0d1117; --bg2:#141b24; --card:#1a2230; --card2:#212b3b;
    --line:#2a3548; --text:#e6edf3; --muted:#8b97ad; --muted2:#6b7689;
    --up:#22c55e; --down:#ef4444; --warn:#f59e0b; --accent:#38bdf8;
    --gold:#fbbf24;
  }
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:var(--bg);color:var(--text);font-family:"Segoe UI","Microsoft YaHei",system-ui,sans-serif;
       font-size:14px;line-height:1.5;padding:16px;min-height:100vh}
  h1{font-size:20px;font-weight:600}
  h2{font-size:15px;font-weight:600;margin-bottom:10px;color:var(--text);
     border-left:3px solid var(--accent);padding-left:8px}
  .header{display:flex;justify-content:space-between;align-items:center;
          background:linear-gradient(90deg,#1a2230,#141b24);padding:14px 18px;
          border-radius:10px;border:1px solid var(--line);margin-bottom:14px;flex-wrap:wrap;gap:10px}
  .header .title{display:flex;align-items:center;gap:10px}
  .header .dot{width:10px;height:10px;border-radius:50%;background:var(--up);box-shadow:0 0 8px var(--up);animation:pulse 1.6s infinite}
  .header .sub{color:var(--muted);font-size:12px;margin-top:2px}
  @keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}
  .header .meta{display:flex;align-items:center;gap:14px;font-size:12px;color:var(--muted);flex-wrap:wrap}
  .stale{color:var(--warn);font-weight:600}
  .live{color:var(--up)}
  button.trigger{background:var(--accent);color:#03111c;border:none;padding:7px 14px;border-radius:6px;
        cursor:pointer;font-weight:600;font-size:12px}
  button.trigger:hover{filter:brightness(1.1)}
  button.trigger:disabled{opacity:.5;cursor:not-allowed}

  .cards{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;margin-bottom:14px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
  .card .label{color:var(--muted);font-size:12px;margin-bottom:6px}
  .card .value{font-size:20px;font-weight:700}
  .card .value.up{color:var(--up)} .card .value.down{color:var(--down)}
  .card .sub{font-size:11px;color:var(--muted2);margin-top:4px}
  @media(max-width:1100px){.cards{grid-template-columns:repeat(3,1fr)}}
  @media(max-width:640px){.cards{grid-template-columns:repeat(2,1fr)}}

  .middle{display:grid;grid-template-columns:5fr 7fr;gap:14px;margin-bottom:14px}
  @media(max-width:900px){.middle{grid-template-columns:1fr}}
  .panel{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
  .ratio-hero{display:flex;align-items:baseline;gap:12px;margin:6px 0 10px}
  .ratio-hero .big{font-size:44px;font-weight:700;letter-spacing:-1px}
  .ratio-hero .tag{font-size:11px;padding:3px 8px;border-radius:4px;background:var(--card2);color:var(--muted)}
  .idx-row{display:flex;gap:18px;margin-bottom:12px;font-size:12px;color:var(--muted)}
  .idx-row b{color:var(--text);font-size:14px;margin-left:4px}
  .pct{margin-left:3px;font-weight:600} .pct.up{color:var(--up)} .pct.down{color:var(--down)}
  .streaks{display:grid;grid-template-columns:1fr 1fr;gap:10px 18px;margin:10px 0}
  .streak .sh{display:flex;justify-content:space-between;font-size:12px;color:var(--muted);margin-bottom:4px}
  .streak .bar{height:8px;background:var(--card2);border-radius:4px;overflow:hidden}
  .streak .fill{height:100%;border-radius:4px;transition:width .5s}
  .fill.low{background:var(--up)} .fill.stop{background:var(--warn)} .fill.high{background:var(--down)} .fill.below{background:var(--accent)}
  .streak.done .sh{color:var(--text)}
  .hint{background:var(--card2);border:1px solid var(--line);border-radius:8px;padding:10px 12px;
        font-size:13px;color:var(--text);margin-top:8px;line-height:1.6}
  .hint b{color:var(--accent)}
  .phase-badge{display:inline-block;padding:3px 10px;border-radius:4px;font-size:12px;font-weight:600}
  .phase-WAIT{background:#1e3a5f;color:#7dd3fc}
  .phase-CYB{background:#14532d;color:#86efac}

  table{width:100%;border-collapse:collapse;font-size:12.5px}
  th,td{padding:7px 8px;text-align:left;border-bottom:1px solid var(--line)}
  th{color:var(--muted);font-weight:600;background:var(--card2);position:sticky;top:0}
  td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
  .act{font-weight:600}
  .act.buy{color:var(--up)} .act.sell{color:var(--down)} .act.info{color:var(--muted)}
  .trade-wrap{max-height:340px;overflow:auto;border:1px solid var(--line);border-radius:8px}
  .empty{color:var(--muted2);text-align:center;padding:30px;font-size:13px}

  .chart-box{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin-bottom:14px}
  .chart-box .chart-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px}
  .chart-box .chart-head .legend{font-size:11px;color:var(--muted)}
  .chart-box .chart-head .legend span{margin-left:14px}
  .chart{width:100%;height:340px}
  .chart.small{height:220px}
  .foot{text-align:center;color:var(--muted2);font-size:11px;padding:14px 0 4px}
</style>
</head>
<body>

<div class="header">
  <div class="title">
    <div class="dot"></div>
    <div>
      <h1>红利比策略 · 实时模拟实盘</h1>
      <div class="sub">创业板指 399006 / 中证红利 000922 &nbsp;|&nbsp; 交易标的：创业板ETF 159915</div>
    </div>
  </div>
  <div class="meta">
    <span id="quoteStatus" class="live">● 实时</span>
    <span id="quoteTime">--</span>
    <button class="trigger" id="btnTrigger" onclick="doTrigger()">手动触发今日交易</button>
  </div>
</div>

<!-- 账户概览 -->
<div class="cards" id="cards">
  <div class="card"><div class="label">总资产</div><div class="value" id="kTotal">--</div><div class="sub" id="kInit">初始 --</div></div>
  <div class="card"><div class="label">持仓市值</div><div class="value" id="kPos">--</div><div class="sub" id="kShares">-- 份</div></div>
  <div class="card"><div class="label">可用现金</div><div class="value" id="kCash">--</div><div class="sub">ETF 价 <span id="kEtf">--</span></div></div>
  <div class="card"><div class="label">累计收益</div><div class="value" id="kRet">--</div><div class="sub" id="kRetAmt">--</div></div>
  <div class="card"><div class="label">当日收益</div><div class="value" id="kDay">--</div><div class="sub">最近执行 <span id="kLast">--</span></div></div>
  <div class="card"><div class="label">当前阶段</div><div class="value" id="kPhase" style="font-size:18px">--</div><div class="sub">第 <span id="kRound">0</span> 轮</div></div>
</div>

<div class="middle">
  <!-- 信号面板 -->
  <div class="panel">
    <h2>红利比信号</h2>
    <div class="ratio-hero">
      <div class="big" id="rBig">--</div>
      <div class="tag" id="rTag">--</div>
    </div>
    <div class="idx-row">
      <span>创业板指 <b id="rCyb">--</b><span class="pct" id="rCybPct"></span></span>
      <span>中证红利 <b id="rDiv">--</b><span class="pct" id="rDivPct"></span></span>
    </div>
    <div class="streaks">
      <div class="streak" id="sk-low"><div class="sh"><span>低于 0.40（建仓）</span><span><b id="n-low">0</b>/5 日</span></div><div class="bar"><div class="fill low" id="f-low" style="width:0"></div></div></div>
      <div class="streak" id="sk-stop"><div class="sh"><span>高于 0.60（停买）</span><span><b id="n-stop">0</b>/5 日</span></div><div class="bar"><div class="fill stop" id="f-stop" style="width:0"></div></div></div>
      <div class="streak" id="sk-high"><div class="sh"><span>高于 0.70（减半）</span><span><b id="n-high">0</b>/5 日</span></div><div class="bar"><div class="fill high" id="f-high" style="width:0"></div></div></div>
      <div class="streak" id="sk-below"><div class="sh"><span>回落到 0.70 以下（清仓）</span><span><b id="n-below">0</b>/5 日</span></div><div class="bar"><div class="fill below" id="f-below" style="width:0"></div></div></div>
    </div>
    <div class="hint" id="rHint">加载中…</div>
  </div>

  <!-- 交易记录 -->
  <div class="panel">
    <h2>交易记录</h2>
    <div class="trade-wrap" id="tradeWrap"><div class="empty">暂无记录</div></div>
  </div>
</div>

<!-- 红利比图表 -->
<div class="chart-box">
  <div class="chart-head">
    <h2 style="margin:0;border:none;padding:0">创业板指 / 中证红利 比值走势</h2>
    <div class="legend">
      <span>━ 比值</span>
      <span style="color:var(--up)">▲ 买入</span>
      <span style="color:var(--down)">▼ 卖出</span>
      <span>┄ 阈值 0.40 / 0.60 / 0.70</span>
    </div>
  </div>
  <div id="chartRatio" class="chart"></div>
</div>

<!-- 净值曲线 -->
<div class="chart-box">
  <div class="chart-head">
    <h2 style="margin:0;border:none;padding:0">账户净值曲线</h2>
    <div class="legend" id="eqLegend"></div>
  </div>
  <div id="chartEquity" class="chart small"></div>
</div>

<div class="foot">数据来源：东方财富实时行情 · 状态持久化于本地 data/live.db · 每日 14:50 自动执行（交易日）· 仅供策略演示，非投资建议</div>

<script>
/* ---- ECharts 加载（国内 CDN 多重兜底）---- */
var CDNS = [
  "https://cdn.staticfile.net/echarts/5.4.3/echarts.min.js",
  "https://cdn.bootcdn.net/ajax/libs/echarts/5.4.3/echarts.min.js",
  "https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"
];
var chartRatio = null, chartEquity = null, APP_READY = false;

function loadScript(src){
  return new Promise((res,rej)=>{
    var s=document.createElement('script'); s.src=src; s.async=true;
    s.onload=()=>res(); s.onerror=()=>rej();
    document.head.appendChild(s);
  });
}
async function tryLoadEcharts(i){
  if(i>=CDNS.length){ document.getElementById('chartRatio').innerHTML='<div class="empty">ECharts 图表库加载失败，请检查网络后刷新</div>'; return; }
  try{ await loadScript(CDNS[i]); APP_READY=true; initCharts(); refreshAll(); }
  catch(e){ tryLoadEcharts(i+1); }
}

/* ---- 工具 ---- */
function fmt(n,d){ if(n===null||n===undefined||isNaN(n)) return '--'; return Number(n).toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d}); }
function pctEl(v){ if(v===null||v===undefined||isNaN(v)) return ''; var s=(v>=0?'+':'')+v.toFixed(2)+'%'; return '<span class="pct '+(v>=0?'up':'down')+'">'+s+'</span>'; }
function setText(id,v){ var el=document.getElementById(id); if(el) el.textContent=v; }

function zoneOf(ratio,t){
  if(ratio==null) return {name:'--',color:'#8b97ad'};
  if(ratio<t.r_low) return {name:'< '+t.r_low+' 建仓区',color:'var(--up)'};
  if(ratio<t.r_stop) return {name:t.r_low+' ~ '+t.r_stop+' 持有/定投',color:'var(--gold)'};
  if(ratio<t.r_high) return {name:t.r_stop+' ~ '+t.r_high+' 警戒',color:'var(--warn)'};
  return {name:'> '+t.r_high+' 止盈区',color:'var(--down)'};
}

/* ---- 渲染面板 ---- */
function renderDashboard(d){
  var t=d.thresholds;
  setText('kTotal', fmt(d.total,2));
  setText('kInit','初始 '+fmt(d.init_capital,0));
  setText('kPos', fmt(d.position_value,2));
  setText('kShares', fmt(d.shares,2));
  setText('kCash', fmt(d.cash,2));
  setText('kEtf', fmt(d.etf_price,3));
  var ret=d.total_return;
  var retEl=document.getElementById('kRet'); retEl.textContent=(ret>=0?'+':'')+fmt(ret,2)+'%'; retEl.className='value '+(ret>=0?'up':'down');
  var amt=d.total-d.init_capital;
  setText('kRetAmt',(amt>=0?'+':'')+fmt(amt,2));
  var day=d.day_return;
  var dayEl=document.getElementById('kDay'); dayEl.textContent=(day>=0?'+':'')+fmt(day,2)+'%'; dayEl.className='value '+(day>=0?'up':'down');
  setText('kLast', d.last_date||'未执行');
  var ph=document.getElementById('kPhase'); ph.textContent=d.phase_label; ph.className='phase-badge phase-'+d.phase;
  setText('kRound', d.round_no);

  // 信号
  var r=d.ratio;
  setText('rBig', r==null?'--':r.toFixed(4));
  var z=zoneOf(r,t); var tag=document.getElementById('rTag'); tag.textContent=z.name; tag.style.color=z.color;
  setText('rCyb', fmt(d.cyb,2)); setText('rDiv', fmt(d.div,2));
  document.getElementById('rCybPct').innerHTML=pctEl(d.cyb_pct);
  document.getElementById('rDivPct').innerHTML=pctEl(d.div_pct);

  var sk=d.streaks, c=t.confirm;
  [['low','r_low'],['stop','r_stop'],['high','r_high'],['below','r_high']].forEach(function(p){
    var key=p[0], n=sk[key]||0;
    setText('n-'+key, n);
    var f=document.getElementById('f-'+key); f.style.width=Math.min(100,n/c*100)+'%';
    var box=document.getElementById('sk-'+key); box.classList.toggle('done', n>=c);
  });
  setText('rHint', d.hint);
  document.getElementById('rHint').innerHTML = (d.hint||'').replace(/(\d+\.?\d*)/g,'<b>$1</b>');

  setText('quoteTime', d.quote_time||'');
  var st=document.getElementById('quoteStatus');
  if(d.stale){ st.textContent='● 数据延迟'; st.className='stale'; } else { st.textContent='● 实时'; st.className='live'; }
}

function renderTrades(list){
  var wrap=document.getElementById('tradeWrap');
  if(!list||!list.length){ wrap.innerHTML='<div class="empty">暂无交易记录</div>'; return; }
  var h='<table><thead><tr><th>日期</th><th>轮</th><th>动作</th><th class="num">比值</th><th class="num">金额</th><th class="num">份额</th><th>说明</th></tr></thead><tbody>';
  list.forEach(function(t){
    var cls=/买入|开启/.test(t.action)?'buy':(/止盈|清仓/.test(t.action)?'sell':'info');
    h+='<tr><td>'+(t.date||'')+'</td><td>'+(t.round_no??'')+'</td>'
      +'<td class="act '+cls+'">'+(t.action||'')+'</td>'
      +'<td class="num">'+(t.ratio==null?'-':t.ratio.toFixed(4))+'</td>'
      +'<td class="num">'+(t.amount==null?'-':fmt(t.amount,2))+'</td>'
      +'<td class="num">'+(t.shares==null?'-':fmt(t.shares,2))+'</td>'
      +'<td style="color:var(--muted);font-size:11px">'+(t.note||'')+'</td></tr>';
  });
  h+='</tbody></table>'; wrap.innerHTML=h;
}

/* ---- 图表 ---- */
function initCharts(){
  chartRatio = echarts.init(document.getElementById('chartRatio'),'dark');
  chartEquity = echarts.init(document.getElementById('chartEquity'),'dark');
  window.addEventListener('resize',function(){ chartRatio.resize(); chartEquity.resize(); });
}

function renderRatio(data){
  if(!chartRatio) return;
  var hist=data.history||[], rt=data.realtime||{}, today=data.today, t=data.thresholds;
  var pts=[];
  hist.forEach(function(h){ if(h.ratio!=null) pts.push([h.date, +h.ratio]); });
  if(rt.ratio!=null){
    if(pts.length && pts[pts.length-1][0]===today) pts[pts.length-1][1]=+rt.ratio;
    else pts.push([today, +rt.ratio]);
  }
  var buyPts=[], sellPts=[];
  (data.trades||[]).forEach(function(tr){
    if(!tr.date||tr.ratio==null) return;
    if(/买入|开启/.test(tr.action)) buyPts.push({coord:[tr.date,+tr.ratio],value:'买'});
    else if(/止盈|清仓/.test(tr.action)) sellPts.push({coord:[tr.date,+tr.ratio],value:'卖'});
  });
  var lastMark=[];
  if(rt.ratio!=null && pts.length) lastMark.push({coord:pts[pts.length-1], value:rt.ratio.toFixed(4)});

  chartRatio.setOption({
    backgroundColor:'transparent',
    tooltip:{trigger:'axis',axisPointer:{type:'cross'},
      formatter:function(p){ if(!p||!p.length) return ''; var x=p[0].axisValue; var s=x+'<br/>'; p.forEach(function(it){ s+=it.marker+it.seriesName+': <b>'+it.value[1].toFixed(4)+'</b><br/>'; }); return s; }},
    grid:{left:55,right:30,top:30,bottom:55},
    xAxis:{type:'time',axisLine:{lineStyle:{color:'#3a4556'}},splitLine:{show:false},axisLabel:{color:'#8b97ad'}},
    yAxis:{type:'value',scale:true,axisLine:{show:false},axisLabel:{color:'#8b97ad'},splitLine:{lineStyle:{color:'#1e2738'}}},
    dataZoom:[{type:'inside'},{type:'slider',height:18,bottom:8,backgroundColor:'#1a2230',fillerColor:'rgba(56,189,248,0.15)',borderColor:'#2a3548',textStyle:{color:'#8b97ad'}}],
    series:[{
      name:'红利比', type:'line', data:pts, smooth:true, symbol:'none',
      lineStyle:{color:'#fbbf24',width:2},
      areaStyle:{color:{type:'linear',x:0,y:0,x2:0,y2:1,colorStops:[{offset:0,color:'rgba(251,191,36,0.25)'},{offset:1,color:'rgba(251,191,36,0)'}]}},
      markLine:{silent:true,symbol:'none',lineStyle:{type:'dashed',width:1},
        data:[
          {yAxis:t.r_low,name:'<'+t.r_low+' 建仓',lineStyle:{color:'#22c55e'},label:{formatter:'< '+t.r_low+' 建仓',color:'#22c55e',position:'insideEndTop'}},
          {yAxis:t.r_stop,name:'>'+t.r_stop+' 停买',lineStyle:{color:'#f59e0b'},label:{formatter:'> '+t.r_stop+' 停买',color:'#f59e0b',position:'insideEndTop'}},
          {yAxis:t.r_high,name:'>'+t.r_high+' 减半',lineStyle:{color:'#ef4444'},label:{formatter:'> '+t.r_high+' 减半',color:'#ef4444',position:'insideEndTop'}}
        ]},
      markPoint:{symbol:'pin',symbolSize:34,
        data:buyPts.map(function(p){return {coord:p.coord,value:p.value,itemStyle:{color:'#22c55e'},label:{color:'#fff',fontSize:10}};})
              .concat(sellPts.map(function(p){return {coord:p.coord,value:p.value,itemStyle:{color:'#ef4444'},label:{color:'#fff',fontSize:10}};}))
              .concat(lastMark.map(function(p){return {coord:p.coord,value:p.value,symbolSize:46,itemStyle:{color:'#38bdf8'},label:{color:'#fff',fontSize:10,fontWeight:'bold'}};}))
      }
    }]
  });
}

function renderEquity(list){
  if(!chartEquity) return;
  var leg=document.getElementById('eqLegend');
  if(!list||!list.length){ leg.innerHTML='暂无净值数据（首次交易后生成）'; chartEquity.clear(); chartEquity.setOption({title:{text:'暂无净值数据',left:'center',top:'center',textStyle:{color:'#6b7689',fontSize:13}}}); return; }
  var pts=list.map(function(e){return [e.date, +e.total];});
  var last=list[list.length-1], init=list[0].total;
  leg.innerHTML='最新 <b style="color:var(--text)">'+fmt(last.total,2)+'</b> · 阶段 <b style="color:var(--accent)">'+last.phase+'</b>';
  chartEquity.setOption({
    backgroundColor:'transparent',
    tooltip:{trigger:'axis',formatter:function(p){return p[0].axisValue+'<br/>净值: <b>'+fmt(p[0].value[1],2)+'</b>';}},
    grid:{left:60,right:20,top:15,bottom:30},
    xAxis:{type:'time',axisLine:{lineStyle:{color:'#3a4556'}},axisLabel:{color:'#8b97ad'}},
    yAxis:{type:'value',scale:true,axisLabel:{color:'#8b97ad'},splitLine:{lineStyle:{color:'#1e2738'}}},
    series:[{name:'净值',type:'line',data:pts,smooth:true,symbol:'none',
      lineStyle:{color:'#38bdf8',width:2},
      areaStyle:{color:{type:'linear',x:0,y:0,x2:0,y2:1,colorStops:[{offset:0,color:'rgba(56,189,248,0.3)'},{offset:1,color:'rgba(56,189,248,0)'}]}}}]
  });
}

/* ---- 拉取 ---- */
function getJSON(url){ return fetch(url,{cache:'no-store'}).then(r=>r.json()); }

function refreshAll(){
  getJSON('/api/dashboard').then(renderDashboard).catch(e=>console.warn('dashboard',e));
  getJSON('/api/ratio').then(renderRatio).catch(e=>console.warn('ratio',e));
  getJSON('/api/trades').then(renderTrades).catch(e=>console.warn('trades',e));
  getJSON('/api/equity').then(renderEquity).catch(e=>console.warn('equity',e));
}

function doTrigger(){
  var btn=document.getElementById('btnTrigger'); btn.disabled=true; btn.textContent='执行中…';
  getJSON('/api/trigger').then(function(res){
    var msg = res && res.reason ? res.reason : ('触发结果：'+JSON.stringify(res));
    alert(msg);
    refreshAll();
    setTimeout(refreshAll, 8000);   // 后台执行需几秒，稍后再刷一次抓取结果
  }).catch(e=>alert('触发失败：'+e)).finally(()=>{ btn.disabled=false; btn.textContent='手动触发今日交易'; });
}

/* 启动 */
tryLoadEcharts(0);
setInterval(function(){
  getJSON('/api/dashboard').then(renderDashboard).catch(()=>{});
  getJSON('/api/ratio').then(renderRatio).catch(()=>{});
}, 10000);
setInterval(function(){
  getJSON('/api/trades').then(renderTrades).catch(()=>{});
  getJSON('/api/equity').then(renderEquity).catch(()=>{});
}, 30000);
</script>
</body>
</html>

```

## engine.py

**职责**：回测核心状态机（被各回测脚本复用）

```python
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

```

## chinext_only_strategy.py

**职责**：纯创业板策略回测（网站所用法）

```python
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

```

## original_strategy.py

**职责**：原策略回测（双资产 + 网格）

```python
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

```

## compare_alt.py

**职责**：多策略变体横向对比

```python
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

```

## calibrate_alt.py

**职责**：阈值分位数标定工具

```python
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

```

## fetch_data.py

**职责**：历史日线抓取

```python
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

```

## report.py

**职责**：HTML 回测报告生成

```python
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

```

## joinquant_chinext_only.py

**职责**：聚宽平台版策略代码

```python
# -*- coding: utf-8 -*-
"""聚宽策略：红利比定投，只交易创业板 ETF。

直接复制到聚宽策略编辑器使用。交易标的：159915.XSHE（创业板 ETF）。
红利比 = 创业板指 / 红利指数，仅用于计算信号，不交易任何红利资产。
分母自动探测：优先中证红利 000922.XSHG（原策略口径）；若账号无该指数数据权限，
自动降级为上证红利 000015.XSHG 并用本地校准的等效阈值（回测与原策略几乎一致）。
每天 14:50 用指数前一交易日收盘价计算红利比并下单，近似原策略的收盘执行
（盘中当日日线未收盘，取上一交易日收盘价，避免未来函数；attribute_history 失败时
用 get_price 显式指定上一交易日兜底）。

规则：
  1. 红利比 = 创业板指 / 中证红利，连续 5 日 < 0.40：
     开启新一轮，每日买入一份；单份 = 开启时总资产 / 500。
  2. 连续 5 日 > 0.60：停止买入，保留已有持仓。
  3. 连续 5 日 > 0.70：卖出一半创业板持仓。
  4. 随后连续 5 日 < 0.70：清仓创业板，持有现金，等待下一轮。

不包含 2150 点网格，不购买中证红利基金。
"""

import pandas as pd


def initialize(context):
    g.etf = '159915.XSHE'
    g.cyb_index = '399006.XSHE'

    # 分母候选：优先原中证红利 000922（账号有数据权限时用原阈值）；
    # 否则自动降级到上证红利 000015（本地校准的等效阈值，回测与原策略收益/回撤几乎一致）。
    # 首笔交易时探测选定。注意 510880 红利ETF 虽一定有数据但跟踪误差大、回撤高，不纳入。
    g.div_candidates = [
        ('000922.XSHG', 0.40,   0.60,   0.70),
        ('000015.XSHG', 0.6975, 1.0740, 1.2427),
    ]
    g.div_index = None
    g.r_low = g.r_stop = g.r_high = 0.0

    set_benchmark(g.cyb_index)
    set_option('use_real_price', True)
    set_option('avoid_future_data', True)
    set_order_cost(
        OrderCost(
            open_tax=0,
            close_tax=0,
            open_commission=0.0003,
            close_commission=0.0003,
            close_today_commission=0,
            min_commission=5,
        ),
        type='fund',
    )

    g.confirm = 5
    g.dca_units = 500

    g.in_round = False
    g.buy_enabled = True
    g.half_sold = False
    g.round_capital = 0.0
    g.dca_unit = 0.0

    g.low_days = 0
    g.stop_days = 0
    g.high_days = 0
    g.below_high_days = 0

    log.set_level('order', 'error')
    run_daily(trade, time='14:50')

    # 启动自检：确认候选分母在聚宽是否被识别（返回 None 说明代码不对）
    for code, _, _, _ in g.div_candidates:
        info = get_security_info(code)
        log.info('[自检] 标的 %s -> %s' % (code, info))


def _prev_trade_day(context):
    """聚宽 context.previous_date 即上一交易日（已收盘的完整日线，avoid_future_data 不拦截）。"""
    try:
        return context.previous_date
    except Exception as e:
        log.warn('[取数] 取 context.previous_date 失败: %s' % e)
        return None


def _last_close(security, prev_day, quiet=False):
    """取指数上一交易日收盘价。

    聚宽对部分指数（如 000922 中证红利）用 attribute_history 可能返回 nan，
    因此增加 get_price 兜底：显式指定 end_date=上一交易日（已收盘的完整日线，
    avoid_future_data 不会拦截）。两种方式任一成功即返回。
    不用 get_current_data().last_price：回测对指数经常返回 None。
    """
    # 方法一：attribute_history（盘中安全，返回上一交易日）
    df = attribute_history(security, 1, '1d', ['close'], skip_paused=False, fq='none')
    if df is not None and len(df) > 0:
        v = df['close'].iloc[-1]
        if v is not None and not pd.isna(v):
            return float(v)

    # 方法二：get_price，end_date 显式指向上一交易日（已收盘）
    if prev_day is not None:
        try:
            df2 = get_price(security, count=1, end_date=prev_day,
                            frequency='daily', fields=['close'], fq='none')
            if df2 is not None and len(df2) > 0:
                v2 = df2['close'].iloc[-1]
                if v2 is not None and not pd.isna(v2):
                    return float(v2)
        except Exception as e:
            log.warn('[取数] get_price 取 %s (end=%s) 失败: %s' % (security, prev_day, e))

    if not quiet:
        log.warn('[取数] %s 两种方式均未取到收盘价，请确认该指数在聚宽的数据权限' % security)
    return None


def _pick_div_index(context):
    """首笔交易时探测：按优先级选第一个能取到收盘价的分母，并加载对应阈值。"""
    prev_day = _prev_trade_day(context)
    for code, low, stop, high in g.div_candidates:
        price = _last_close(code, prev_day, quiet=True)
        if price is not None and price > 0:
            g.div_index = code
            g.r_low, g.r_stop, g.r_high = low, stop, high
            log.info('[分母选定] %s，阈值 r_low=%.4f r_stop=%.4f r_high=%.4f（上一交易日收盘=%.2f）'
                     % (code, low, stop, high, price))
            return True
    log.error('[分母选定] 所有候选分母均取不到收盘价 %s，策略将空仓不交易。'
              % [c for c, _, _, _ in g.div_candidates])
    return False


def get_ratio(context):
    """红利比 = 创业板指收盘 / 分母收盘。返回 (ratio, cyb_close, div_close)。"""
    if g.div_index is None:
        if not _pick_div_index(context):
            return None, None, None
    prev_day = _prev_trade_day(context)
    cyb_price = _last_close(g.cyb_index, prev_day)
    div_price = _last_close(g.div_index, prev_day)
    if cyb_price is None or div_price is None or div_price <= 0:
        return None, cyb_price, div_price
    return cyb_price / div_price, cyb_price, div_price


def update_streaks(ratio):
    if ratio < g.r_low:
        g.low_days += 1
    else:
        g.low_days = 0

    if ratio > g.r_stop:
        g.stop_days += 1
    else:
        g.stop_days = 0

    if ratio > g.r_high:
        g.high_days += 1
    else:
        g.high_days = 0

    if ratio < g.r_high:
        g.below_high_days += 1
    else:
        g.below_high_days = 0


def get_position(context):
    return context.portfolio.positions.get(g.etf)


def buy_one_unit(context):
    """按可用资金买入一份，order_value 会按 ETF 最小交易单位取整。"""
    current = get_current_data()[g.etf]
    price = current.last_price
    if current.paused or price is None or price <= 0:
        return

    # 预留少量现金支付佣金，避免因费用导致订单失败。
    amount = min(g.dca_unit, context.portfolio.available_cash * 0.995)
    if amount < price * 100:
        return

    order = order_value(g.etf, amount)
    if order is not None:
        log.info('定投买入 %s，计划金额 %.2f，价格 %.3f' % (g.etf, amount, price))


def start_round(context):
    g.in_round = True
    g.buy_enabled = True
    g.half_sold = False
    g.round_capital = context.portfolio.total_value
    g.dca_unit = g.round_capital / float(g.dca_units)
    log.info(
        '红利比连续 %d 日低于 %.2f，开启创业板轮次；总资产 %.2f，单份 %.2f'
        % (g.confirm, g.r_low, g.round_capital, g.dca_unit)
    )
    buy_one_unit(context)


def sell_half(context):
    position = get_position(context)
    if position is None or position.total_amount <= 0:
        return False

    target_value = position.value * 0.5
    order_target_value(g.etf, target_value)
    g.half_sold = True
    g.below_high_days = 0
    log.info('红利比连续 %d 日高于 %.2f，卖出一半创业板持仓' % (g.confirm, g.r_high))
    return True


def clear_position(context):
    order_target(g.etf, 0)
    log.info('红利比连续 %d 日低于 %.2f，清仓创业板并持有现金' % (g.confirm, g.r_high))

    g.in_round = False
    g.buy_enabled = True
    g.half_sold = False
    g.round_capital = 0.0
    g.dca_unit = 0.0


def trade(context):
    ratio, cyb_price, div_price = get_ratio(context)

    # 每日调试日志：在聚宽「日志」面板可确认指数点位、红利比、连续天数是否正常
    phase = 'CYB(持仓中)' if g.in_round else 'CASH(空仓等待)'
    log.info(
        '[信号] %s 创业板指=%.2f 分母(%s)=%.2f 红利比=%.4f | '
        'low=%d stop=%d high=%d belowHigh=%d | 阶段=%s 可买=%s 半卖=%s 总资产=%.2f'
        % (
            context.current_dt.date(),
            cyb_price if cyb_price else 0.0,
            g.div_index or '未选定',
            div_price if div_price else 0.0,
            ratio if ratio else 0.0,
            g.low_days, g.stop_days, g.high_days, g.below_high_days,
            phase, g.buy_enabled, g.half_sold, context.portfolio.total_value,
        )
    )

    if ratio is None:
        log.warn('红利比为 None，本日跳过交易。请检查 399006.XSHE / %s 的数据是否可用。'
                 % (g.div_index or '候选分母'))
        return

    update_streaks(ratio)

    if not g.in_round:
        if g.low_days >= g.confirm:
            start_round(context)
        return

    if g.stop_days >= g.confirm and g.buy_enabled:
        g.buy_enabled = False
        log.info('红利比连续 %d 日高于 %.2f，停止每日买入' % (g.confirm, g.r_stop))

    if g.high_days >= g.confirm and not g.half_sold:
        if sell_half(context):
            return

    if g.half_sold:
        if g.below_high_days >= g.confirm:
            clear_position(context)
        return

    if g.buy_enabled:
        buy_one_unit(context)

```
