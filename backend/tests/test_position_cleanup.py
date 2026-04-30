import pytest


def test_sync_to_db_deletes_closed_positions(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.models.position import Position
    from app.models.position import PositionMarket
    from app.db import Base
    from executor.future_executor import FutureExecutor

    db_path = tmp_path / "pos_cleanup.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    db = SessionLocal()
    try:
        db.add(
            Position(
                user_id=1,
                symbol="CZCE.FG609",
                direction="long",
                volume=1,
                market=PositionMarket.future,
                mode="real",
            )
        )
        db.commit()

        ex = FutureExecutor()
        ex.user_id = 1
        ex.is_sim = False
        ex.get_positions = lambda: {}
        ex.get_orders = lambda: {}

        ex.sync_to_db(db)
        db.commit()

        rows = db.query(Position).filter(Position.user_id == 1).all()
        assert rows == []
    finally:
        db.close()
