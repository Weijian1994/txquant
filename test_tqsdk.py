import logging
import os
from tqsdk import TqApi, TqAuth, TqKq

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 禁用TQSDK日志
os.environ['TQSDK_LOG_LEVEL'] = 'ERROR'
logger.info("TQSDK日志已禁用")

# 测试TQSDK连接和开仓
def test_tqsdk():
    logger.info("开始测试TQSDK...")
    
    try:
        # 尝试使用TqKq进行模拟交易
        logger.info("尝试连接TQSDK模拟交易...")
        api = TqApi(TqKq(), auth=TqAuth("test", "test"))
        logger.info("连接成功!")
        
        # 获取行情数据
        logger.info("获取螺纹钢主连行情...")
        symbol = "SHFE.rb888"
        klines = api.get_kline_serial(symbol, duration_seconds=60, data_length=1)
        api.wait_update()
        
        if len(klines) > 0:
            current_price = klines['close'][-1]
            logger.info(f"当前价格: {current_price}")
            
            # 测试开仓
            logger.info("测试开仓...")
            order = api.insert_order(
                symbol=symbol,
                direction="BUY",
                offset="OPEN",
                volume=1,
                price=current_price
            )
            
            # 等待订单成交
            while order.status == "ALIVE":
                api.wait_update()
            
            logger.info(f"开仓结果: {order.status}")
            if order.status == "FINISHED":
                logger.info("✅ 开仓成功!")
            else:
                logger.error(f"❌ 开仓失败: {order.status}")
        else:
            logger.error("获取行情失败")
            
    except Exception as e:
        logger.error(f"测试失败: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if 'api' in locals():
            api.close()
            logger.info("API已关闭")

if __name__ == "__main__":
    test_tqsdk()
