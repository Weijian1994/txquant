import os
import importlib


def test_setup_logging_dev_uses_pid_file(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    monkeypatch.setenv("APP_ENV", "dev")
    import app.config as config_mod
    importlib.reload(config_mod)
    import app.core.logging as logging_mod
    importlib.reload(logging_mod)
    assert str(os.getpid()) in logging_mod.LOG_FILE


def test_setup_logging_does_not_add_file_handler_in_test(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("LOG_LEVEL", "INFO")

    import app.config as config_mod
    importlib.reload(config_mod)
    assert getattr(config_mod.settings, "app_env", None) == "test"

    from app.core.logging import setup_logging
    root = setup_logging()
    file_handlers = [h for h in root.handlers if h.__class__.__name__.endswith("FileHandler")]
    assert file_handlers == []


def test_price_service_has_positions_check_works_with_legacy_schema(monkeypatch):
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE positions (id INTEGER PRIMARY KEY)"))
        conn.execute(text("INSERT INTO positions (id) VALUES (1)"))

    SessionLocal = sessionmaker(bind=engine)

    import app.db as db_mod
    monkeypatch.setattr(db_mod, "SessionLocal", SessionLocal)

    from app.core import cache_utils
    monkeypatch.setattr(cache_utils, "get_cache", lambda *args, **kwargs: None)
    monkeypatch.setattr(cache_utils, "set_cache", lambda *args, **kwargs: None)

    from app.services.price_service_v2 import PriceServiceV2
    svc = PriceServiceV2()
    svc._check_should_run_sync()
    assert svc._has_positions is True
