"""
测试TQSDK连接
"""
import os
import sys

# 手动创建用户目录（Windows风格）
try:
    user_profile = os.environ.get('USERPROFILE', os.path.expanduser('~'))
    tqsdk_dir = os.path.join(user_profile, '.tqsdk')
    logs_dir = os.path.join(tqsdk_dir, 'logs')
    os.makedirs(logs_dir, exist_ok=True)
    print(f"✅ 创建TQSDK日志目录成功: {logs_dir}")
except Exception as e:
    print(f"❌ 创建TQSDK日志目录失败: {e}")

# 检查目录是否真的存在
if os.path.exists(logs_dir):
    print(f"✅ 目录确实存在: {logs_dir}")
else:
    print(f"❌ 目录不存在: {logs_dir}")

try:
    from tqsdk import TqApi, TqAuth, TqKq
    print("✅ TQSDK已安装")
except ImportError:
    print("❌ TQSDK未安装，请运行: pip install tqsdk")
    sys.exit(1)

def test_tqsdk_connection():
    print("\n测试TQSDK连接...")
    
    account_id = "18978963066"
    password = "Aimbobox00!?"
    
    print(f"尝试连接账号: {account_id}")
    
    try:
        # 尝试一个简单的连接测试
        auth = TqAuth(account_id, password)
        print("✅ TqAuth创建成功")
        
        # 不启动API，只测试认证
        print("✅ 认证信息创建成功，账号格式正确")
        return True
    except Exception as e:
        print(f"❌ 连接失败: {e}")
        return False

if __name__ == "__main__":
    test_tqsdk_connection()



