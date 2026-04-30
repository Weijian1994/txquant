import os
import tempfile
import unittest

from sqlalchemy import create_engine
from sqlalchemy import inspect

from app.db import Base
from app.models import user, compliance, strategy, account, backtest, order, position, operation_log


class TestDbSchema(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_path = os.path.join(tempfile.gettempdir(), f"test_txquant_{os.getpid()}.db")
        cls.engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})

    def test_tables_created(self):
        Base.metadata.create_all(bind=self.engine)
        inspector = inspect(self.engine)
        tables = inspector.get_table_names()
        self.assertIn("users", tables)
        self.assertIn("strategies", tables)
        self.assertIn("positions", tables)

    def test_users_table_has_expected_columns(self):
        Base.metadata.create_all(bind=self.engine)
        inspector = inspect(self.engine)
        cols = {c["name"] for c in inspector.get_columns("users")}
        self.assertIn("id", cols)
        self.assertIn("username", cols)
        self.assertIn("password_hash", cols)
