from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy import text
from sqlalchemy.orm import DeclarativeBase, sessionmaker


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "storage"
DATA_DIR.mkdir(exist_ok=True)

DATABASE_URL = f"sqlite:///{DATA_DIR / 'medilens.sqlite3'}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_sqlite_schema() -> None:
    """Small dev-time migration helper for the prototype SQLite database."""
    with engine.begin() as connection:
        columns = connection.execute(text("PRAGMA table_info(diet_plans)")).fetchall()
        if columns and "plan_json" not in {column[1] for column in columns}:
            connection.execute(text("ALTER TABLE diet_plans ADD COLUMN plan_json TEXT"))
