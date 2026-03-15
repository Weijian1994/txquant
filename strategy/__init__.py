"""
策略核心包。从 docs/策略源码.py 加载 TradingSystem，供 engine 与 backtest 调用。
若已复制为 strategy_src.py 则优先使用本地模块。
"""
from pathlib import Path
import sys

def _load_trading_system():
    # 项目根 = 当前包所在目录的父目录
    root = Path(__file__).resolve().parent.parent
    docs_src = root / "docs" / "策略源码.py"
    local_src = Path(__file__).resolve().parent / "strategy_src.py"

    if local_src.exists():
        import importlib.util
        spec = importlib.util.spec_from_file_location("strategy_src", local_src)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["strategy_src"] = mod
        spec.loader.exec_module(mod)
        return mod.TradingSystem

    if docs_src.exists():
        import importlib.util
        spec = importlib.util.spec_from_file_location("celue_src", docs_src)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["celue_src"] = mod
        spec.loader.exec_module(mod)
        return mod.TradingSystem

    return None

TradingSystem = _load_trading_system()

__all__ = ["TradingSystem"]
