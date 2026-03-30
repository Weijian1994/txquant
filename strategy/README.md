# 策略核心

供引擎与回测复用。设计文档与实现计划约定：策略核心将 `docs/策略源码.py` 迁入或在此引用。

## 使用方式

- **方式一**：从项目根目录运行 backend 时，可 `from strategy import TradingSystem`。本包会从 `docs/策略源码.py` 动态加载并导出 `TradingSystem`。
- **方式二**：将 `docs/策略源码.py` 复制为 `strategy/strategy_src.py` 后，可直接 `from strategy.strategy_src import TradingSystem`，无需依赖 docs 路径。

## 接口

- `TradingSystem(total_capital=100000)`：构造交易系统。
- `execute_strategy(symbol: str, df: pd.DataFrame)`：执行策略，入参为品种与 K 线 DataFrame。

引擎/回测按设计文档 7.1 调用上述接口。

## 部分成交处理

策略核心支持部分成交处理，主要功能包括：

### 1. 订单执行
- 模拟券商API的订单执行逻辑
- 支持部分成交、滑点等情况
- 仓位越大，部分成交的概率越高

### 2. 订单状态管理
- 支持订单状态查询和更新
- 支持部分成交订单的处理
- 支持撤单操作

### 3. 成交反馈
- 模拟券商API的成交反馈机制
- 支持回调函数通知
- 实时更新订单状态

### 4. 风险控制
- 基于实际成交仓位计算盈亏
- 基于实际成交价格计算止损止盈
- 确保风险控制的准确性

### 5. 数据记录
- 记录目标仓位、实际成交仓位、成交比例
- 记录下单价格、实际成交价格
- 完整的交易执行报告

### 使用示例

```python
from strategy.trading_system import TradingSystem

# 初始化交易系统
system = TradingSystem(total_capital=100000)

# 执行策略
system.execute_strategy('rb2605', df)

# 获取交易执行报告
report = system.executor.generate_trade_execution_report()
print(f"总交易次数: {report['statistics']['total_trades']}")
print(f"完全成交次数: {report['statistics']['filled_trades']}")
print(f"部分成交次数: {report['statistics']['partial_filled_trades']}")
print(f"平均成交比例: {report['statistics']['average_filled_percentage']:.1f}%")

# 获取活跃订单
active_orders = system.executor.get_active_orders()
for order in active_orders:
    print(f"订单 {order['order_id']}: {order['filled_percentage']:.1f}% 已成交")

# 撤单
result = system.executor.cancel_order(order_id)
if result['status'] == 'success':
    print(f"撤单成功: {order_id}")
```

## 券商对接

策略核心支持与券商API对接，进行实盘交易。

### 支持的券商

- **股票交易**：
  - 国金证券、华泰证券等（支持QMT）
  - 中信证券、招商证券等（支持Ptrade）

- **期货交易**：
  - 所有支持CTP的期货公司

### 对接方式

1. **QMT（迅投）**：用于股票交易
2. **CTP（上期技术）**：用于期货交易

### 安装依赖

```bash
# 股票交易（QMT）
pip install xtquant

# 期货交易（CTP）
pip install vnpy_ctp
```

### 配置示例

#### QMT配置

```python
qmt_config = {
    "account_id": "12345678",  # 资金账号
    "path": "D:\\QMT"  # QMT安装路径
}
```

#### CTP配置

```python
ctp_config = {
    "broker_id": "9999",  # 期货公司代码
    "investor_id": "123456",  # 投资者账号
    "password": "your_password",  # 密码
    "front_address": "tcp://180.168.146.187:10101"  # 前置机地址
}
```

### 使用示例

```python
from strategy.broker_adapter import BrokerAdapterFactory, TradeExecutorWithBroker

# 股票交易（QMT）
qmt_config = {
    "account_id": "12345678",
    "path": "D:\\QMT"
}

# 创建QMT适配器
qmt_adapter = BrokerAdapterFactory.create_adapter("qmt", qmt_config)

# 创建交易执行器
executor = TradeExecutorWithBroker(qmt_adapter)

# 连接券商
if executor.connect():
    print("QMT连接成功")
    
    # 发送订单
    result = executor.execute_trade({
        "symbol": "600000.SH",
        "direction": "BUY",
        "entry_price": 10.5,
        "position_size": 1000
    })
    print(f"订单结果: {result}")
    
    # 断开连接
    executor.disconnect()

# 期货交易（CTP）
ctp_config = {
    "broker_id": "9999",
    "investor_id": "123456",
    "password": "your_password",
    "front_address": "tcp://180.168.146.187:10101"
}

# 创建CTP适配器
ctp_adapter = BrokerAdapterFactory.create_adapter("ctp", ctp_config)

# 创建交易执行器
executor = TradeExecutorWithBroker(ctp_adapter)

# 连接券商
if executor.connect():
    print("CTP连接成功")
    
    # 发送订单
    result = executor.execute_trade({
        "symbol": "rb2505",
        "direction": "BUY",
        "entry_price": 3500,
        "position_size": 1
    })
    print(f"订单结果: {result}")
    
    # 断开连接
    executor.disconnect()
```

### 注意事项

1. **程序化交易报备**：
   - 需要向券商和交易所报备程序化交易
   - 高频交易将面临更严格的监管

2. **实盘交易风险**：
   - 实盘交易前请充分测试和验证
   - 市场有风险，投资需谨慎

3. **API使用限制**：
   - 不同券商的API可能有使用限制
   - 请遵守券商的API使用规范

4. **网络连接**：
   - 确保网络连接稳定
   - 实现适当的错误处理和重试机制

## 版本历史

- **v1.0**：初始版本
- **v1.1**：添加部分成交处理功能
- **v1.2**：添加券商对接功能
