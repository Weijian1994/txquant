from executor.future_executor import get_executor

# 检查执行器的平仓行为
executor = get_executor()
print('执行器连接状态:', executor.connected)

if not executor.connected:
    print('尝试连接执行器...')
    executor.connect('test', 'test', is_sim=True)
    print('连接后状态:', executor.connected)

print('尝试平仓 SHFE.rb2605...')
order = executor.close_position('SHFE.rb2605')
print('平仓结果:', order is not None)
if order:
    print('订单ID:', order.order_id, '状态:', order.status)

# 断开连接
executor.disconnect()
print('执行器已断开连接')
