from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.db.base import Base
from backend.db.session import build_engine, get_db
from backend.main import app

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture()
def engine(tmp_path):
    engine = build_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture()
def session(session_factory):
    with session_factory() as session:
        yield session


@pytest.fixture()
def client(session_factory):
    """A TestClient whose get_db dependency points at the throwaway database.

    Built without a context manager on purpose: entering one would run the
    app's lifespan, and init_db would create the real database file.
    """

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()
