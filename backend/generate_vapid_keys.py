#!/usr/bin/env python3
"""
生成VAPID密钥对，用于Web Push通知
"""

from py_vapid import Vapid

def generate_vapid_keys():
    """生成VAPID密钥对"""
    # 创建Vapid实例
    vapid = Vapid()
    
    # 生成密钥
    vapid.generate_keys()
    
    # 生成VAPID头信息，获取公钥的base64编码
    import base64
    from cryptography.hazmat.primitives import serialization
    
    # 获取私钥的PEM格式
    private_key_pem = vapid.private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    ).decode('utf-8')
    
    # 获取公钥的PEM格式
    public_key_pem = vapid.public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode('utf-8')
    
    # 打印密钥
    print("VAPID私钥 (用于后端):")
    print(private_key_pem)
    print("\nVAPID公钥 (用于前端):")
    print(public_key_pem)
    
    # 保存到文件
    with open('vapid_keys.txt', 'w') as f:
        f.write(f"VAPID私钥:\n{private_key_pem}\n\n")
        f.write(f"VAPID公钥:\n{public_key_pem}\n")
    
    print("\n密钥已保存到 vapid_keys.txt 文件")

if __name__ == "__main__":
    try:
        generate_vapid_keys()
    except ImportError:
        print("请先安装 py-vapid 库: pip install py-vapid")
