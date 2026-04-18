import sys
sys.path.insert(0, '/home/ubuntu/txquant/backend/.deps')
sys.path.insert(0, '/home/ubuntu/txquant')
sys.path.insert(0, '/home/ubuntu/txquant/backend')
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os
import dotenv

# 设置TQSDK配置目录到可写的txquant目录
tqsdk_home = '/home/ubuntu/txquant/.tqsdk'
os.environ['TQSDK_HOME'] = tqsdk_home
os.makedirs(tqsdk_home, exist_ok=True)

dotenv.load_dotenv('/home/ubuntu/txquant/backend/.env')

try:
    import tqsdk
    from tqsdk import TqAuth, TqKq
    print("✅ TQSDK 已导入，版本:", tqsdk.__version__)
except Exception as e:
    print("⚠️ TQSDK 导入失败:", e)
    tqsdk = None

print("=" * 60)
print("趋势跟踪策略 - 真实数据回测")
print("=" * 60)

玻璃期货费用 = {
    'open_fee': 6.0,
    'close_fee': 6.0,
    'close_today_fee': 6.0,
    'contract_unit': 20,
}

print(f"\n玻璃期货费用:")
print(f"  开仓: {玻璃期货费用['open_fee']}元/手")
print(f"  平仓: {玻璃期货费用['close_fee']}元/手")
print(f"  每手总费用: {玻璃期货费用['open_fee'] + 玻璃期货费用['close_fee']}元")

def get_real_data(symbol, duration_seconds=60, start_date=None, end_date=None):
    """
    从TQSDK获取真实数据
    :param symbol: 合约代码
    :param duration_seconds: K线周期（秒）
    :param start_date: 开始日期
    :param end_date: 结束日期
    :return: DataFrame
    """
    if not tqsdk:
        print("⚠️ TQSDK 不可用，使用模拟数据")
        return None

    try:
        tq_username = os.getenv('TQ_AUTH_USERNAME')
        tq_password = os.getenv('TQ_AUTH_PASSWORD')
        tq_company = os.getenv('TQ_FUTURE_COMPANY')
        
        print(f"\n正在从TQSDK获取数据: {symbol}")
        print(f"  认证信息: {tq_username} @ {tq_company}")
        print(f"  TQSDK配置目录: {os.environ['TQSDK_HOME']}")
        
        if tq_username and tq_password:
            auth = TqAuth(tq_username, tq_password)
            api = tqsdk.TqApi(TqKq(), auth=auth)
        else:
            api = tqsdk.TqApi()
        
        if start_date is None:
            start_date = datetime.now() - timedelta(days=30)
        if end_date is None:
            end_date = datetime.now()

        klines = api.get_kline_serial(symbol, duration_seconds, 
                                   data_length=2400, 
                                   end_dt=end_date)
        
        data = []
        for i in range(len(klines)):
            data.append({
                'datetime': pd.Timestamp(klines['datetime'][i]).strftime('%Y-%m-%d %H:%M:%S'),
                'open': klines['open'][i],
                'high': klines['high'][i],
                'low': klines['low'][i],
                'close': klines['close'][i],
                'volume': klines['volume'][i]
            })
        
        api.close()
        
        df = pd.DataFrame(data)
        df['datetime'] = pd.to_datetime(df['datetime'])
        df = df.set_index('datetime')
        
        print(f"✅ 成功获取 {len(df)} 条K线数据")
        print(f"   时间范围: {df.index.min()} - {df.index.max()}")
        print(f"   价格范围: {df['close'].min():.2f} - {df['close'].max():.2f}")
        print(f"   波动率: {df['close'].pct_change().std()*100:.2f}%")
        
        return df
    except Exception as e:
        print(f"⚠️ 获取数据失败: {e}")
        return None

def generate_simulation_data():
    """
    生成模拟数据作为备用
    """
    np.random.seed(42)
    num_points = 9600
    start_time = datetime.now() - timedelta(days=40)
    dates = [start_time + timedelta(minutes=i) for i in range(num_points)]

    price = 1200.0
    data = []
    trend_direction = 1
    trend_duration = 0
    trend_types = ['strong_up', 'weak_up', 'strong_down', 'weak_down', 'sideways']
    current_trend_type = 'strong_up'

    for i in range(num_points):
        trend_duration += 1

        if trend_duration > 120 + np.random.randint(-30, 60):
            if current_trend_type in ['strong_up', 'weak_up']:
                next_type = np.random.choice(['sideways', 'weak_down', 'strong_down'], p=[0.3, 0.4, 0.3])
            elif current_trend_type in ['strong_down', 'weak_down']:
                next_type = np.random.choice(['sideways', 'weak_up', 'strong_up'], p=[0.3, 0.4, 0.3])
            else:
                next_type = np.random.choice(['strong_up', 'weak_up', 'strong_down', 'weak_down'], p=[0.25, 0.25, 0.25, 0.25])
            current_trend_type = next_type
            trend_duration = 0

        if current_trend_type == 'strong_up':
            trend_direction = 1.0
            base_move = 1.5
            noise_range = 1.5
        elif current_trend_type == 'weak_up':
            trend_direction = 0.5
            base_move = 0.8
            noise_range = 2.0
        elif current_trend_type == 'strong_down':
            trend_direction = -1.0
            base_move = 1.5
            noise_range = 1.5
        elif current_trend_type == 'weak_down':
            trend_direction = -0.5
            base_move = 0.8
            noise_range = 2.0
        else:
            trend_direction = 0.0
            base_move = 0.3
            noise_range = 2.5

        if i % 10 == 0:
            noise = np.random.uniform(-noise_range, noise_range)
        else:
            noise = np.random.uniform(-noise_range/2, noise_range/2)

        price += trend_direction * base_move + noise
        price = max(1050, min(1350, price))

        data.append({
            'datetime': dates[i].strftime('%Y-%m-%d %H:%M:%S'),
            'open': round(price + np.random.uniform(-0.3, 0.3), 2),
            'high': round(price + abs(np.random.uniform(0, 1)), 2),
            'low': round(price - abs(np.random.uniform(0, 1)), 2),
            'close': round(price, 2),
            'volume': np.random.randint(300000, 2500000)
        })

    df = pd.DataFrame(data)
    df['datetime'] = pd.to_datetime(df['datetime'])
    df = df.set_index('datetime')

    print(f"\n模拟真实市场数据: {len(df)} 条K线 ({len(df)/60/24:.1f}天)")
    print(f"价格范围: {df['close'].min():.2f} - {df['close'].max():.2f}")
    print(f"波动率: {df['close'].pct_change().std()*100:.2f}%")

    return df

def calculate_ma(prices, period):
    return prices.rolling(window=period).mean()

def calculate_atr(df, period=14):
    high = df['high']
    low = df['low']
    close = df['close']
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = abs(high - prev_close)
    tr3 = abs(low - prev_close)
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean()
    return atr

def run_trend_backtest(df, params, initial_capital=100000.0):
    capital = initial_capital
    position = None
    trades = []
    equity_curve = [capital]

    ma_short = params['ma_short']
    ma_long = params['ma_long']
    atr_period = params['atr_period']
    atr_multiplier = params['atr_multiplier']
    position_size_pct = params['position_size_pct']
    max_holding_bars = params['max_holding_bars']

    open_fee = 玻璃期货费用['open_fee']
    close_fee = 玻璃期货费用['close_fee']

    df['ma_short'] = calculate_ma(df['close'], ma_short)
    df['ma_long'] = calculate_ma(df['close'], ma_long)
    df['atr'] = calculate_atr(df, atr_period)

    for i in range(ma_long + 1, len(df)):
        current_price = df.iloc[i]['close']
        current_time = df.index[i]
        current_atr = df.iloc[i]['atr']

        if np.isnan(current_atr) or current_atr == 0:
            current_atr = 10

        if position:
            direction = position['direction']
            entry_price = position['entry_price']
            size = position['size']
            bars_held = i - position['entry_bar']

            exit_reason = None
            pnl = 0

            if direction == 'BUY':
                stop_loss = position['stop_loss']
                trailing_stop = position['trailing_stop']
                current_stop = max(stop_loss, trailing_stop)
                if current_price <= current_stop:
                    exit_reason = "止损"
                    pnl = (current_stop - entry_price) * size
                elif bars_held >= max_holding_bars:
                    exit_reason = "时间到期"
                    pnl = (current_price - entry_price) * size
                elif df.iloc[i]['ma_short'] < df.iloc[i]['ma_long'] and bars_held >= 5:
                    exit_reason = "趋势结束"
                    pnl = (current_price - entry_price) * size
            else:
                stop_loss = position['stop_loss']
                trailing_stop = position['trailing_stop']
                current_stop = min(stop_loss, trailing_stop)
                if current_price >= current_stop:
                    exit_reason = "止损"
                    pnl = (entry_price - current_stop) * size
                elif bars_held >= max_holding_bars:
                    exit_reason = "时间到期"
                    pnl = (entry_price - current_price) * size
                elif df.iloc[i]['ma_short'] > df.iloc[i]['ma_long'] and bars_held >= 5:
                    exit_reason = "趋势结束"
                    pnl = (entry_price - current_price) * size

            if exit_reason:
                net_pnl = pnl - open_fee - close_fee
                capital += net_pnl
                trades.append({
                    'entry_time': position['entry_time'],
                    'exit_time': current_time,
                    'direction': direction,
                    'entry_price': entry_price,
                    'exit_price': current_price,
                    'pnl': net_pnl,
                    'gross_pnl': pnl,
                    'fees': open_fee + close_fee,
                    'holding_bars': bars_held,
                    'reason': exit_reason
                })
                position = None

        if not position:
            ma_short_val = df.iloc[i]['ma_short']
            ma_long_val = df.iloc[i]['ma_long']
            prev_ma_short = df.iloc[i-1]['ma_short']
            prev_ma_long = df.iloc[i-1]['ma_long']

            if not np.isnan(ma_short_val) and not np.isnan(ma_long_val):
                if prev_ma_short <= prev_ma_long and ma_short_val > ma_long_val:
                    stop_loss = current_price - atr_multiplier * current_atr
                    trailing_stop = current_price * (1 - atr_multiplier * 0.3 / 100)
                    trade_capital = capital * position_size_pct
                    size = int(trade_capital / current_price)
                    if size > 0:
                        capital -= open_fee
                        position = {
                            'entry_time': current_time,
                            'entry_price': current_price,
                            'entry_bar': i,
                            'direction': 'BUY',
                            'size': size,
                            'stop_loss': stop_loss,
                            'trailing_stop': trailing_stop
                        }

                elif prev_ma_short >= prev_ma_long and ma_short_val < ma_long_val:
                    stop_loss = current_price + atr_multiplier * current_atr
                    trailing_stop = current_price * (1 + atr_multiplier * 0.3 / 100)
                    trade_capital = capital * position_size_pct
                    size = int(trade_capital / current_price)
                    if size > 0:
                        capital -= open_fee
                        position = {
                            'entry_time': current_time,
                            'entry_price': current_price,
                            'entry_bar': i,
                            'direction': 'SELL',
                            'size': size,
                            'stop_loss': stop_loss,
                            'trailing_stop': trailing_stop
                        }

        current_equity = capital
        if position:
            if position['direction'] == 'BUY':
                current_equity += (current_price - position['entry_price']) * position['size']
            else:
                current_equity += (position['entry_price'] - current_price) * position['size']
        equity_curve.append(current_equity)

    if position and len(df) > 0:
        final_price = df.iloc[-1]['close']
        if position['direction'] == 'BUY':
            pnl = (final_price - position['entry_price']) * position['size']
        else:
            pnl = (position['entry_price'] - final_price) * position['size']
        net_pnl = pnl - open_fee - close_fee - 玻璃期货费用['close_today_fee']
        capital += net_pnl
        bars_held = len(df) - 1 - position['entry_bar']
        trades.append({
            'entry_time': position['entry_time'],
            'exit_time': df.index[-1],
            'direction': position['direction'],
            'entry_price': position['entry_price'],
            'exit_price': final_price,
            'pnl': net_pnl,
            'gross_pnl': pnl,
            'fees': open_fee + close_fee + 玻璃期货费用['close_today_fee'],
            'holding_bars': bars_held,
            'reason': '收盘平仓'
        })

    return {'trades': trades, 'equity_curve': equity_curve, 'final_capital': capital}

print("\n" + "=" * 60)
print("获取玻璃期货真实数据")
print("=" * 60)

df = get_real_data("KQ.m@CZCE.fg")

if df is None or len(df) < 200:
    print("\n⚠️ 真实数据不足，使用模拟数据")
    df = generate_simulation_data()

print("\n" + "=" * 60)
print("趋势跟踪策略回测")
print("=" * 60)

param_sets = [
    {
        'name': '快速趋势 MA10/30',
        'params': {
            'ma_short': 10,
            'ma_long': 30,
            'atr_period': 14,
            'atr_multiplier': 1.5,
            'position_size_pct': 0.3,
            'max_holding_bars': 60
        }
    },
    {
        'name': '中期趋势 MA20/60',
        'params': {
            'ma_short': 20,
            'ma_long': 60,
            'atr_period': 14,
            'atr_multiplier': 2.0,
            'position_size_pct': 0.4,
            'max_holding_bars': 120
        }
    },
    {
        'name': '长期趋势 MA30/90',
        'params': {
            'ma_short': 30,
            'ma_long': 90,
            'atr_period': 20,
            'atr_multiplier': 2.5,
            'position_size_pct': 0.5,
            'max_holding_bars': 240
        }
    }
]

results = []
for ps in param_sets:
    print(f"\n{ps['name']}")
    print("-" * 40)
    result = run_trend_backtest(df, ps['params'])

    if result['trades']:
        winning = [t for t in result['trades'] if t['pnl'] > 0]
        losing = [t for t in result['trades'] if t['pnl'] <= 0]
        win_rate = len(winning) / len(result['trades'])
        total_fees = sum(t['fees'] for t in result['trades'])
        total_pnl = sum(t['pnl'] for t in result['trades'])
        avg_holding = np.mean([t['holding_bars'] for t in result['trades']])

        profit_factor = sum(t['gross_pnl'] for t in winning) / abs(sum(t['gross_pnl'] for t in losing)) if losing else float('inf')

        print(f"  交易次数: {len(result['trades'])}")
        print(f"  胜率: {win_rate:.1%}")
        print(f"  总盈亏: {total_pnl:.2f}元")
        print(f"  总手续费: {total_fees:.2f}元")
        print(f"  手续费占比: {abs(total_fees/total_pnl)*100:.1f}%" if total_pnl != 0 else "  手续费占比: N/A")
        print(f"  平均持仓: {avg_holding:.0f}根K线 ({avg_holding/60:.1f}小时)")
        print(f"  盈亏比: {profit_factor:.2f}")

        if winning:
            avg_profit = np.mean([t['pnl'] for t in winning])
            print(f"  平均盈利: {avg_profit:.2f}元")
        if losing:
            avg_loss = np.mean([t['pnl'] for t in losing])
            print(f"  平均亏损: {avg_loss:.2f}元")

        exit_reasons = {}
        for t in result['trades']:
            r = t['reason']
            exit_reasons[r] = exit_reasons.get(r, 0) + 1
        print(f"  出场原因: {exit_reasons}")

        results.append({
            'name': ps['name'],
            'trades': len(result['trades']),
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'total_fees': total_fees,
            'avg_holding': avg_holding,
            'profit_factor': profit_factor
        })

print("\n" + "=" * 60)
print("综合对比")
print("=" * 60)
print(f"{'类型':<25} {'交易':>6} {'胜率':>8} {'总盈亏':>10} {'手续费':>10} {'盈亏比':>8}")
print("-" * 70)
for r in results:
    print(f"{r['name']:<25} {r['trades']:>6} {r['win_rate']:>8.1%} {r['total_pnl']:>10.0f} {r['total_fees']:>10.0f} {r['profit_factor']:>8.2f}")

print("\n" + "=" * 60)
print("盈利分析")
print("=" * 60)

if results:
    best = max(results, key=lambda x: x['total_pnl'])
    worst = min(results, key=lambda x: x['total_pnl'])

    print(f"\n最佳策略: {best['name']}")
    print(f"  总盈亏: {best['total_pnl']:.2f}元")
    print(f"  胜率: {best['win_rate']:.1%}")
    print(f"  盈亏比: {best['profit_factor']:.2f}")

    print(f"\n最差策略: {worst['name']}")
    print(f"  总盈亏: {worst['total_pnl']:.2f}元")
    print(f"  胜率: {worst['win_rate']:.1%}")

    profitable = sum(1 for r in results if r['total_pnl'] > 0)
    print(f"\n盈利策略数: {profitable}/{len(results)}")

    print("\n关键结论:")
    if best['total_pnl'] > 0:
        print(f"  ✅ 趋势跟踪策略在{'' if df is not None and len(df) >= 200 else '模拟'}数据中能够盈利")
        print(f"  ✅ {best['name']} 表现最佳")
    else:
        print(f"  ⚠️ 所有策略均亏损，需要调整参数")
        print(f"  ⚠️ 可能原因: 震荡市场占比过高 / ATR设置不合理")

print("\n" + "=" * 60)