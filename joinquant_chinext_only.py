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
