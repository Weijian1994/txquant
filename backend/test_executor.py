import logging
logging.basicConfig(level=logging.INFO)
from executor.future_executor import FutureExecutor

if __name__ == "__main__":
    print("开始连接...")
    executor = FutureExecutor()
    success = executor.connect('18978963066', 'Aimbobox00!?', is_sim=True)
    print("连接结果:", success)
    print("连接状态:", executor.connected)
    if executor.connected:
        print("获取账户信息:", executor.get_account())
        executor.disconnect()
    else:
        print("连接失败")