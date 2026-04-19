#!/usr/bin/env python3
"""
测试真实交易场景下的速率限制功能
"""
import time
import sys
import os

# 添加父目录到Python路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from executor.future_executor import FutureExecutor


def test_realistic_trading_scenario():
    """测试真实交易场景"""
    executor = FutureExecutor()
    
    # 重置计数器
    executor._today_operations.clear()
    executor._today_operations_by_type.clear()
    
    symbol = "SHFE.fg2609"
    
    print("开始测试真实交易场景...")
    print("=" * 60)
    
    # 模拟一个典型的交易会话
    operations = []
    
    # 1. 初始查询操作
    for i in range(5):
        operations.append(("query", symbol))
    
    # 2. 下单操作
    for i in range(3):
        operations.append(("trade", symbol))
    
    # 3. 查询操作
    for i in range(4):
        operations.append(("query", symbol))
    
    # 4. 撤单操作
    for i in range(2):
        operations.append(("trade", symbol))
    
    # 5. 更多查询操作
    for i in range(6):
        operations.append(("query", symbol))
    
    print(f"模拟 {len(operations)} 次操作")
    print("=" * 60)
    
    # 执行操作
    successful = 0
    failed = 0
    
    for i, (op_type, op_symbol) in enumerate(operations):
        result = executor._check_operation_rate_limit(op_symbol, operation_type=op_type)
        if result:
            successful += 1
            print(f"操作 {i+1}/{len(operations)}: {op_type} - 成功")
        else:
            failed += 1
            print(f"操作 {i+1}/{len(operations)}: {op_type} - 失败 (速率限制)")
        
        # 模拟操作间隔
        time.sleep(0.2)
    
    print("=" * 60)
    print(f"测试完成: 成功 {successful}, 失败 {failed}")
    print(f"总操作次数: {executor._today_operations.get(symbol, 0)}")
    if symbol in executor._today_operations_by_type:
        print(f"交易操作次数: {executor._today_operations_by_type[symbol]['trade']}")
        print(f"查询操作次数: {executor._today_operations_by_type[symbol]['query']}")
    print("=" * 60)


def test_high_frequency_scenario():
    """测试高频操作场景"""
    executor = FutureExecutor()
    
    # 重置计数器
    executor._today_operations.clear()
    executor._today_operations_by_type.clear()
    
    symbol = "SHFE.fg2609"
    
    print("\n开始测试高频操作场景...")
    print("=" * 60)
    
    # 模拟高频操作
    operations = []
    
    # 快速连续操作
    for i in range(15):
        operations.append(("trade" if i % 3 == 0 else "query", symbol))
    
    print(f"模拟 {len(operations)} 次快速连续操作")
    print("=" * 60)
    
    # 执行操作
    successful = 0
    failed = 0
    
    for i, (op_type, op_symbol) in enumerate(operations):
        result = executor._check_operation_rate_limit(op_symbol, operation_type=op_type)
        if result:
            successful += 1
            print(f"操作 {i+1}/{len(operations)}: {op_type} - 成功")
        else:
            failed += 1
            print(f"操作 {i+1}/{len(operations)}: {op_type} - 失败 (速率限制)")
        
        # 不 sleep，模拟高频操作
    
    print("=" * 60)
    print(f"测试完成: 成功 {successful}, 失败 {failed}")
    print(f"总操作次数: {executor._today_operations.get(symbol, 0)}")
    if symbol in executor._today_operations_by_type:
        print(f"交易操作次数: {executor._today_operations_by_type[symbol]['trade']}")
        print(f"查询操作次数: {executor._today_operations_by_type[symbol]['query']}")
    print("=" * 60)


def test_daily_limit_scenario():
    """测试每日限制场景"""
    executor = FutureExecutor()
    
    # 重置计数器
    executor._today_operations.clear()
    executor._today_operations_by_type.clear()
    
    symbol = "SHFE.fg2609"
    
    print("\n开始测试每日限制场景...")
    print("=" * 60)
    
    # 模拟接近每日限制的操作
    print(f"模拟接近每日限制 ({executor._max_operations_per_day_per_contract} 次)")
    print("=" * 60)
    
    # 设置当前操作次数接近限制
    executor._today_operations[symbol] = 3990
    executor._today_operations_by_type[symbol] = {'trade': 1990, 'query': 2000}
    
    # 执行剩余操作
    operations = []
    for i in range(15):
        operations.append(("trade" if i % 2 == 0 else "query", symbol))
    
    print(f"模拟 {len(operations)} 次操作")
    print("=" * 60)
    
    # 执行操作
    successful = 0
    failed = 0
    
    for i, (op_type, op_symbol) in enumerate(operations):
        result = executor._check_operation_rate_limit(op_symbol, operation_type=op_type)
        if result:
            successful += 1
            print(f"操作 {i+1}/{len(operations)}: {op_type} - 成功")
        else:
            failed += 1
            print(f"操作 {i+1}/{len(operations)}: {op_type} - 失败 (每日限制)")
        
        # 模拟操作间隔
        time.sleep(0.1)
    
    print("=" * 60)
    print(f"测试完成: 成功 {successful}, 失败 {failed}")
    print(f"总操作次数: {executor._today_operations.get(symbol, 0)}")
    if symbol in executor._today_operations_by_type:
        print(f"交易操作次数: {executor._today_operations_by_type[symbol]['trade']}")
        print(f"查询操作次数: {executor._today_operations_by_type[symbol]['query']}")
    print("=" * 60)


if __name__ == "__main__":
    test_realistic_trading_scenario()
    test_high_frequency_scenario()
    test_daily_limit_scenario()
