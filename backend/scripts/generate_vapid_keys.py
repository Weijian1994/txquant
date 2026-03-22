"""生成 VAPID 密钥对用于 Web Push 通知"""

import os
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def generate_vapid_keys():
    """生成 VAPID 密钥对"""
    # 生成 P-256 曲线密钥对
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()

    # 序列化私钥为 PEM 格式
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    ).decode('utf-8')

    # 序列化公钥为 PEM 格式
    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode('utf-8')

    # 生成 Base64URL 格式的公钥（用于前端）
    public_key_raw = public_key.public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint
    )
    import base64
    public_key_base64url = base64.urlsafe_b64encode(public_key_raw).decode('utf-8').rstrip('=')

    return private_pem, public_pem, public_key_base64url


def save_keys_to_file(backend_dir):
    """保存密钥到文件"""
    private_pem, public_pem, public_key_base64url = generate_vapid_keys()

    # 保存到 vapid_keys.txt
    keys_file = os.path.join(backend_dir, "vapid_keys.txt")
    with open(keys_file, "w") as f:
        f.write("# VAPID Keys for Web Push Notifications\n")
        f.write("# Generated automatically\n\n")
        f.write("# Private Key (keep secret!)\n")
        f.write(private_pem)
        f.write("\n# Public Key\n")
        f.write(public_pem)
        f.write(f"\n# Public Key (Base64URL for frontend): {public_key_base64url}\n")

    print(f"✅ VAPID 密钥已生成并保存到: {keys_file}")
    print(f"\n公钥 (Base64URL): {public_key_base64url}")
    print("\n⚠️  请妥善保管私钥，不要提交到版本控制！")

    return keys_file


if __name__ == "__main__":
    # 获取 backend 目录
    script_dir = os.path.dirname(os.path.abspath(__file__))
    backend_dir = os.path.dirname(script_dir)

    # 检查是否已存在
    keys_file = os.path.join(backend_dir, "vapid_keys.txt")
    if os.path.exists(keys_file):
        print(f"⚠️  VAPID 密钥文件已存在: {keys_file}")
        response = input("是否重新生成? (y/N): ")
        if response.lower() != 'y':
            print("取消操作")
            exit(0)

    # 生成密钥
    save_keys_to_file(backend_dir)
