import unittest

from app.core.security import get_password_hash, verify_password


class TestPasswordHash(unittest.TestCase):
    def test_verify_password(self):
        password = "123456"
        hashed_password = get_password_hash(password)
        self.assertTrue(verify_password(password, hashed_password))
        self.assertFalse(verify_password("wrong12", hashed_password))
