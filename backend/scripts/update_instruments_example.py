"""
品种特性数据更新示例脚本
演示如何使用InstrumentUpdater进行数据更新
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import SessionLocal
from engine.instrument_updater import InstrumentUpdater
from engine.instrument_manager import InstrumentManager
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def example_single_update():
    """示例：更新单个品种"""
    logger.info("=== 示例1：更新单个品种 ===")
    
    db = SessionLocal()
    try:
        updater = InstrumentUpdater(db)
        
        # 更新白银的保证金率和涨跌停板
        success = updater.update_single_instrument(
            'ag',
            margin_rate=0.19,
            limit_up_down=0.17
        )
        
        if success:
            logger.info("✅ 单个品种更新成功")
        else:
            logger.warning("❌ 单个品种更新失败")
            
    finally:
        db.close()


def example_batch_update():
    """示例：批量更新多个品种"""
    logger.info("=== 示例2：批量更新多个品种 ===")
    
    db = SessionLocal()
    try:
        updater = InstrumentUpdater(db)
        
        # 准备批量更新数据
        updates = [
            {'symbol': 'MA', 'margin_rate': 0.1, 'limit_up_down': 0.09},
            {'symbol': 'TA', 'margin_rate': 0.1, 'limit_up_down': 0.09},
            {'symbol': 'FG', 'margin_rate': 0.12, 'limit_up_down': 0.1}
        ]
        
        # 执行批量更新
        results = updater.update_multiple_instruments(updates)
        
        logger.info(f"批量更新结果：总计 {results['total']}, "
                   f"成功 {results['success']}, 失败 {results['failed']}")
        
    finally:
        db.close()


def example_csv_export():
    """示例：导出品种数据到CSV"""
    logger.info("=== 示例3：导出品种数据到CSV ===")
    
    db = SessionLocal()
    try:
        updater = InstrumentUpdater(db)
        
        # 导出所有品种
        success = updater.export_to_csv('instruments_export.csv')
        
        if success:
            logger.info("✅ 品种数据已导出到 instruments_export.csv")
        else:
            logger.warning("❌ 导出失败")
            
    finally:
        db.close()


def example_csv_import():
    """示例：从CSV导入品种数据"""
    logger.info("=== 示例4：从CSV导入品种数据 ===")
    
    csv_file = 'instruments_update.csv'
    
    if not os.path.exists(csv_file):
        logger.warning(f"CSV文件不存在：{csv_file}")
        logger.info("请先使用示例3导出数据，然后修改CSV文件，再运行此示例")
        return
    
    db = SessionLocal()
    try:
        updater = InstrumentUpdater(db)
        
        results = updater.import_from_csv(csv_file)
        
        if 'error' in results:
            logger.error(f"导入失败：{results['error']}")
        else:
            logger.info(f"导入结果：总计 {results['total']}, "
                       f"创建 {results['created']}, 更新 {results['updated']}, 失败 {results['failed']}")
            
    finally:
        db.close()


def example_view_history():
    """示例：查看更新历史"""
    logger.info("=== 示例5：查看更新历史 ===")
    
    db = SessionLocal()
    try:
        updater = InstrumentUpdater(db)
        
        history = updater.get_update_history(limit=10)
        
        if history:
            logger.info("最近更新记录：")
            for item in history:
                logger.info(f"  {item['symbol']} ({item['name']}): "
                           f"保证金 {item['margin_rate']:.2%}, "
                           f"涨跌停 {item['limit_up_down']:.2%}, "
                           f"更新时间 {item['updated_at']}")
        else:
            logger.info("暂无更新记录")
            
    finally:
        db.close()


def example_initialize_db():
    """示例：初始化品种数据库"""
    logger.info("=== 示例6：初始化品种数据库 ===")
    
    db = SessionLocal()
    try:
        manager = InstrumentManager(db)
        manager.initialize_default_instruments()
        
        logger.info("✅ 品种数据库初始化完成")
        
    finally:
        db.close()


if __name__ == "__main__":
    print("""
============================================
品种特性数据更新工具使用示例
============================================

1. 初始化数据库
2. 单个品种更新
3. 批量品种更新
4. 导出到CSV
5. 从CSV导入
6. 查看更新历史
7. 运行所有示例
    """)
    
    choice = input("请选择要运行的示例 (1-7): ").strip()
    
    if choice == '1':
        example_initialize_db()
    elif choice == '2':
        example_single_update()
    elif choice == '3':
        example_batch_update()
    elif choice == '4':
        example_csv_export()
    elif choice == '5':
        example_csv_import()
    elif choice == '6':
        example_view_history()
    elif choice == '7':
        example_initialize_db()
        example_single_update()
        example_batch_update()
        example_csv_export()
        example_view_history()
    else:
        print("无效选择")
