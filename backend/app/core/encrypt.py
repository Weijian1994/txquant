import base64
from typing import Optional

from app.config import settings


def _fernet():
    if not settings.encryption_key:
        return None
    from cryptography.fernet import Fernet
    return Fernet(settings.encryption_key.encode())


def encrypt_account_password(plain: str) -> str:
    f = _fernet()
    if f:
        return f.encrypt(plain.encode()).decode()
    return base64.b64encode(plain.encode()).decode()


def decrypt_account_password(encrypted: str) -> str:
    f = _fernet()
    if f:
        return f.decrypt(encrypted.encode()).decode()
    return base64.b64decode(encrypted.encode()).decode()
