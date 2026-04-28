import os
import tempfile
import unittest

os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(tempfile.gettempdir(), f'test_txquant_{os.getpid()}.db')}"

from sqlalchemy import inspect

from app.db import engine, Base
from app.models import user, compliance, strategy, account, backtest, order, position, operation_log


class TestDbSchema(unittest.TestCase):
    def test_tables_created(self):
        Base.metadata.create_all(bind=engine)
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        self.assertIn("users", tables)
        self.assertIn("strategies", tables)
        self.assertIn("positions", tables)

    def test_users_table_has_expected_columns(self):
        Base.metadata.create_all(bind=engine)
        inspector = inspect(engine)
        cols = {c["name"] for c in inspector.get_columns("users")}
        self.assertIn("id", cols)
        self.assertIn("username", cols)
        self.assertIn("password_hash", cols)
