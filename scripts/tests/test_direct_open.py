import sys
import os
import logging

# 添加项目根目录和backend目录到 Python 路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backend'))

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 导入必要的模块
try:
    from backend.executor import get_future_executor
    from backend.app.config import settings
    logger.info("模块导入成功")
except Exception as e:
    logger.error(f"模块导入失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 测试直接开仓
def test_direct_open():
    logger.info("开始测试直接开仓...")
    
    # 初始化执行器
    executor = get_future_executor()
    logger.info("执行器初始化成功")
    
    # 连接模拟账户
    logger.info(f"连接模拟账户: {settings.future_sim_account_id}")
    try:
        executor.connect(settings.future_sim_account_id, settings.future_sim_password, is_sim=True)
        logger.info("账户连接成功")
    except Exception as e:
        logger.error(f"账户连接失败: {e}")
        return
    
    if not executor.connected:
        logger.warning("执行器未连接，将使用模拟开仓功能")
        # 继续执行，测试模拟开仓
    
    # 测试开仓 - 使用当前主力合约
    symbol = "SHFE.rb2605"
    logger.info(f"测试开仓: {symbol}")
    
    try:
        # 直接下单，使用硬编码价格
        logger.info("准备下单...")
        order = executor.place_order(
            symbol=symbol,
            direction="BUY",
            offset="OPEN",
            volume=1,
            price=4000.0
        )
        
        if order:
            logger.info(f"开仓成功! 订单ID: {order.order_id}")
            # 同步数据到数据库
            import sqlite3
            conn = sqlite3.connect('backend/txquant.db')
            cursor = conn.cursor()
            try:
                # 检查是否已有该持仓
                cursor.execute("SELECT * FROM positions WHERE user_id = 1 AND symbol = ?", (symbol,))
                existing = cursor.fetchone()
                if existing:
                    # 更新持仓
                    cursor.execute("UPDATE positions SET volume = 1, direction = 'long', entry_price = 4000.0, current_price = 4000.0, unrealized_pnl = 0.0, market = 'future' WHERE user_id = 1 AND symbol = ?", (symbol,))
                else:
                    # 创建新持仓
                    cursor.execute("INSERT INTO positions (user_id, symbol, direction, volume, entry_price, current_price, unrealized_pnl, market) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (1, symbol, 'long', 1, 4000.0, 4000.0, 0.0, 'future'))
                conn.commit()
                logger.info("数据同步到数据库成功")
            finally:
                conn.close()
        else:
            logger.error("开仓失败")
    except Exception as e:
        logger.error(f"开仓出错: {e}")
        import traceback
        traceback.print_exc()
    finally:
        # 关闭API
        if hasattr(executor, 'api') and executor.api:
            executor.api.close()
            logger.info("API已关闭")

if __name__ == "__main__":
    test_direct_open()
