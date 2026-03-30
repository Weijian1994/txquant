"""
快速更新品种数据 - 简化版
只需要修改下面的字典，然后运行脚本即可
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import SessionLocal
from engine.instrument_updater import InstrumentUpdater

# ============================================
# 在这里修改需要更新的品种数据
# ============================================

UPDATES = {
    # 示例：更新白银
    # 'ag': {'margin_rate': 0.19, 'limit_up_down': 0.17},
    
    # 示例：更新螺纹钢
    # 'rb': {'margin_rate': 0.10, 'limit_up_down': 0.06},
    
    # 添加更多品种...
}

# ============================================


def main():
    if not UPDATES:
        print("请先修改脚本中的 UPDATES 字典，添加需要更新的品种")
        print("\n示例：")
        print("UPDATES = {")
        print("    'ag': {'margin_rate': 0.19, 'limit_up_down': 0.17},")
        print("    'rb': {'margin_rate': 0.10, 'limit_up_down': 0.06},")
        print("}")
        return
    
    db = SessionLocal()
    try:
        updater = InstrumentUpdater(db)
        
        # 转换为批量更新格式
        updates = [
            {'symbol': symbol, **data}
            for symbol, data in UPDATES.items()
        ]
        
        # 执行更新
        results = updater.update_multiple_instruments(updates)
        
        print(f"\n更新完成：")
        print(f"  总计：{results['total']} 个")
        print(f"  成功：{results['success']} 个")
        print(f"  失败：{results['failed']} 个")
        
        if results['failed'] > 0:
            print("\n失败详情：")
            for detail in results['details']:
                if detail['status'] != 'success':
                    print(f"  {detail['symbol']}: {detail['status']}")
        
    finally:
        db.close()


if __name__ == "__main__":
    main()
