from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def get_engine(database: Path):
    database.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(f"sqlite:///{database}", future=True)


def get_session_factory(database: Path):
    engine = get_engine(database)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)
