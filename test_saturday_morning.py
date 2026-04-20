from datetime import datetime, time

# 模拟 TradingRules.is_market_closed 函数
def is_market_closed():
    # 模拟周六凌晨 01:00（周五夜盘延续）
    now = datetime(2026, 4, 25, 1, 0, 0)  # 2026-04-25 是周六
    weekday = now.weekday()
    current_time = now.time()
    
    print(f"当前时间: {now}")
    print(f"星期几: {weekday}")
    print(f"当前时间: {current_time}")

    # 周一到周四夜盘 21:00 开始
    if weekday in [0, 1, 2, 3]:  # 周一到周四
        if time(21, 0, 0) <= current_time <= time(23, 0, 0):
            print("夜盘进行中，返回 False")
            return False  # 夜盘进行中

    # 周五夜盘 21:00 开始（延续到周六02:30）
    if weekday == 4:  # 周五
        if current_time >= time(21, 0, 0):
            print("周五夜盘进行中，返回 False")
            return False  # 周五夜盘进行中
        print("周五白天收盘，返回 True")
        return True  # 周五白天收盘

    # 周六凌晨（周五夜盘延续）
    if weekday == 5:  # 周六
        if current_time <= time(2, 30, 0):
            print("周五夜盘还没结束，返回 False")
            return False  # 周五夜盘还没结束
        print("周六白天收盘，返回 True")
        return True  # 周六白天收盘

    # 周日全天收盘
    if weekday == 6:
        print("周日全天收盘，返回 True")
        return True

    # 期货日盘交易时间
    if time(9, 0, 0) <= current_time < time(10, 15, 0):
        print("日盘交易时间，返回 False")
        return False
    if time(10, 30, 0) <= current_time <= time(11, 30, 0):
        print("日盘交易时间，返回 False")
        return False
    if time(13, 30, 0) <= current_time <= time(15, 0, 0):
        print("日盘交易时间，返回 False")
        return False

    print("其他时间，返回 True")
    return True

# 测试函数
if __name__ == "__main__":
    result = is_market_closed()
    print(f"\n最终结果: is_market_closed() = {result}")
    print(f"is_trading_time = {not result}")
