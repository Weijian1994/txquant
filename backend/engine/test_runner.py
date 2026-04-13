import sys
import os

# 添加项目根目录到 Python 路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

print("Python路径:", sys.path)

try:
    from strategy import TradingSystem
    print("成功导入 TradingSystem")
except Exception as e:
    print("导入失败:", e)
    import traceback
    traceback.print_exc()
