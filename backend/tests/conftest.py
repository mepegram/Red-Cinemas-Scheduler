import os
from collections.abc import Generator

os.environ["APP_ENV"] = "test"
os.environ["ENABLE_DEMO_SEED"] = "false"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app


@pytest.fixture
def db_engine():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def db(db_engine) -> Generator:
    session = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    database = session()
    try:
        yield database
    finally:
        database.close()


@pytest.fixture
def client(db_engine):
    session = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)

    def override_get_db():
        database = session()
        try:
            yield database
        finally:
            database.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
