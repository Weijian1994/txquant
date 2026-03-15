# 策略核心

供引擎与回测复用。设计文档与实现计划约定：策略核心将 `docs/策略源码.py` 迁入或在此引用。

## 使用方式

- **方式一**：从项目根目录运行 backend 时，可 `from strategy import TradingSystem`。本包会从 `docs/策略源码.py` 动态加载并导出 `TradingSystem`。
- **方式二**：将 `docs/策略源码.py` 复制为 `strategy/strategy_src.py` 后，可直接 `from strategy.strategy_src import TradingSystem`，无需依赖 docs 路径。

## 接口

- `TradingSystem(total_capital=100000)`：构造交易系统。
- `execute_strategy(symbol: str, df: pd.DataFrame)`：执行策略，入参为品种与 K 线 DataFrame。

引擎/回测按设计文档 7.1 调用上述接口。
