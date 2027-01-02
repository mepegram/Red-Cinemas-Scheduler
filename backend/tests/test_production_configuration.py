import asyncio
import importlib
from datetime import date, datetime, time

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from pydantic import ValidationError
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.bootstrap_manager import provision_manager
from app.core.config import Settings
from app.db import (
    Base,
    migrate_employee_invitation_roles,
    normalize_database_url,
)
from app.models import (
    EmployeeProfile,
    OperatingHours,
    OperatingHoursOverride,
    Position,
    Schedule,
    ScheduleStatus,
    Shift,
    User,
    UserRole,
)
from app.security import verify_password
from scripts.copy_sqlite_to_postgres import copy_data


def test_publication_migration_preserves_existing_published_schedules():
    engine = create_engine("sqlite://")
    migration = importlib.import_module("migrations.versions.3c492c816a50_separate_schedule_publication")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE schedules (id INTEGER PRIMARY KEY, status VARCHAR NOT NULL)"))
        conn.execute(text("INSERT INTO schedules (id, status) VALUES (1, 'PUBLISHED'), (2, 'DRAFT')"))
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
        rows = conn.execute(text("SELECT status, manager_published, staff_published FROM schedules ORDER BY id")).all()
        assert rows == [("PUBLISHED", 1, 1), ("DRAFT", 0, 0)]
    engine.dispose()


def test_regular_hours_defaults_and_data_migration_preserve_special_dates(db: Session):
    from app.main import seed_reference_data

    seed_reference_data(db)
    db.flush()
    expected = [
        (0, time(11), time(22)),
        (1, time(13), time(21)),
        (2, time(13), time(21)),
        (3, time(13), time(21)),
        (4, time(13), time(21)),
        (5, time(11), time(23)),
        (6, time(11), time(23)),
    ]
    rules = db.query(OperatingHours).order_by(OperatingHours.weekday).all()
    assert [(rule.weekday, rule.opens_at, rule.closes_at) for rule in rules] == expected

    rules[0].is_closed = True
    rules[0].opens_at = None
    rules[0].closes_at = None
    db.delete(rules[5])
    db.add(OperatingHoursOverride(
        service_date=date(2027, 1, 1),
        is_closed=False,
        opens_at=time(12),
        closes_at=time(20),
    ))
    db.flush()

    migration = importlib.import_module(
        "migrations.versions.ce462b74d8a1_update_regular_operating_hours"
    )
    with Operations.context(MigrationContext.configure(db.connection())):
        migration.upgrade()
    db.expire_all()

    rules = db.query(OperatingHours).order_by(OperatingHours.weekday).all()
    assert [(rule.weekday, rule.opens_at, rule.closes_at) for rule in rules] == expected
    assert all(not rule.is_closed for rule in rules)
    override = db.query(OperatingHoursOverride).one()
    assert (override.opens_at, override.closes_at) == (time(12), time(20))

    rules[0].closes_at = time(19)
    db.flush()
    seed_reference_data(db)
    db.flush()
    assert rules[0].closes_at == time(19)


def test_production_settings_require_postgres_and_secure_secrets():
    with pytest.raises(ValidationError, match="Production requires a unique JWT_SECRET"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url="postgresql://user:pass@host/db",
            cors_origins="https://scheduler.example.com",
            enable_demo_seed=False,
        )

    with pytest.raises(ValidationError, match="Production DATABASE_URL must use PostgreSQL"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url="sqlite:///./local.db",
            jwt_secret="a-secure-secret-value-with-more-than-32-chars",
            cors_origins="https://scheduler.example.com",
            enable_demo_seed=False,
        )


def test_vercel_defaults_to_production_and_requires_explicit_secrets(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("ENABLE_DEMO_SEED", raising=False)

    with pytest.raises(ValidationError, match="Production requires a unique JWT_SECRET"):
        Settings(_env_file=None)


def test_production_lifespan_does_not_create_schema_or_seed_data(monkeypatch):
    from app import main

    monkeypatch.setattr(main.settings, "app_env", "production")
    monkeypatch.setattr(
        main.Base.metadata,
        "create_all",
        lambda **_: pytest.fail("Production startup must not create tables"),
    )
    monkeypatch.setattr(
        main,
        "migrate_nullable_fields",
        lambda _: pytest.fail("Production startup must not run schema migrations"),
    )
    monkeypatch.setattr(
        main,
        "seed_database",
        lambda _: pytest.fail("Production startup must not seed demo data"),
    )

    async def start_and_stop():
        async with main.lifespan(main.app):
            pass

    asyncio.run(start_and_stop())


def test_postgres_urls_use_psycopg_three_driver():
    normalized_url = normalize_database_url(
        "postgres://user:pass@host.example/db?sslmode=require"
    )
    assert normalized_url.drivername == "postgresql+psycopg"
    assert normalize_database_url(
        "postgresql+psycopg://user:pass@host.example/db"
    ).drivername == "postgresql+psycopg"
    engine = create_engine(normalized_url, pool_pre_ping=True)
    try:
        assert engine.dialect.name == "postgresql"
        assert engine.dialect.driver == "psycopg"
    finally:
        engine.dispose()


def test_existing_sqlite_invitation_rows_get_employee_role_default():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE employee_invitations (
                id INTEGER PRIMARY KEY,
                code_hash VARCHAR(64) NOT NULL,
                employee_profile_id INTEGER NOT NULL,
                expires_at DATETIME NOT NULL,
                created_at DATETIME NOT NULL
            )
            """
        )
        connection.exec_driver_sql(
            """
            INSERT INTO employee_invitations (
                id, code_hash, employee_profile_id, expires_at, created_at
            ) VALUES (1, 'existing-hash', 1, '2027-01-01', '2026-12-30')
            """
        )

    migrate_employee_invitation_roles(engine)

    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT role FROM employee_invitations WHERE id = 1")
        ).one()
    assert row.role == "EMPLOYEE"
    engine.dispose()


def test_manager_bootstrap_seeds_reference_data_and_prevents_duplicate_admins(
    db: Session,
):
    password = "A-strong-manager-password"
    provision_manager(db, "admin", password)
    db.flush()

    manager = db.query(User).filter(User.username == "admin").one()
    assert manager.role is UserRole.MANAGER
    assert verify_password(password, manager.password_hash)
    assert db.query(Position).count() >= 3
    assert db.query(OperatingHours).count() == 7

    with pytest.raises(ValueError, match="A manager already exists"):
        provision_manager(db, "another-admin", password)


def test_manager_password_rotation_requires_an_existing_active_manager(db: Session):
    provision_manager(db, "admin", "Original-manager-password")
    db.flush()
    manager = db.query(User).filter(User.username == "admin").one()

    provision_manager(
        db,
        "admin",
        "Replacement-manager-password",
        reset_existing=True,
    )
    db.flush()
    assert verify_password("Replacement-manager-password", manager.password_hash)


def _memory_sqlite_engine():
    return create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )


def test_sqlite_copy_preserves_linked_employee_schedule_data():
    source = _memory_sqlite_engine()
    target = _memory_sqlite_engine()
    Base.metadata.create_all(source)
    Base.metadata.create_all(target)
    source_session = sessionmaker(bind=source)()
    position = Position(name="Ushers", active=True)
    employee = EmployeeProfile(
        first_name="Test",
        last_name="Employee",
        active=True,
        employment_status="active",
        positions=[position],
    )
    schedule = Schedule(week_start=date(2026, 1, 4), status=ScheduleStatus.DRAFT)
    shift = Shift(
        schedule=schedule,
        employee=employee,
        position=position,
        starts_at=datetime(2026, 1, 4, 12),
        ends_at=datetime(2026, 1, 4, 18),
    )
    source_session.add_all([position, employee, schedule, shift])
    source_session.commit()

    counts = copy_data(source, target)

    target_session = sessionmaker(bind=target)()
    copied_shift = target_session.query(Shift).one()
    assert counts["employee_profiles"] == 1
    assert copied_shift.employee.first_name == "Test"
    assert copied_shift.schedule.week_start.isoformat() == "2026-01-04"
    assert copied_shift.position.name == "Ushers"
    assert source_session.query(Shift).count() == 1
    source_session.close()
    target_session.close()
    source.dispose()
    target.dispose()


def test_sqlite_copy_refuses_to_overwrite_nonempty_target():
    source = _memory_sqlite_engine()
    target = _memory_sqlite_engine()
    Base.metadata.create_all(source)
    Base.metadata.create_all(target)
    target_session = sessionmaker(bind=target)()
    target_session.add(Position(name="Existing", active=True))
    target_session.commit()

    with pytest.raises(RuntimeError, match="target database is not empty"):
        copy_data(source, target)

    assert target_session.query(Position).count() == 1
    target_session.close()
    source.dispose()
    target.dispose()


def test_sqlite_copy_replaces_target_rows():
    source = _memory_sqlite_engine()
    target = _memory_sqlite_engine()
    Base.metadata.create_all(source)
    Base.metadata.create_all(target)
    source_session = sessionmaker(bind=source)()
    target_session = sessionmaker(bind=target)()
    source_session.add(Position(name="Imported", active=True))
    target_session.add(Position(name="Bootstrap", active=True))
    source_session.commit()
    target_session.commit()

    counts = copy_data(source, target, replace_target=True)

    assert counts["positions"] == 1
    assert [position.name for position in target_session.query(Position).all()] == [
        "Imported"
    ]
    assert source_session.query(Position).one().name == "Imported"
    source_session.close()
    target_session.close()
    source.dispose()
    target.dispose()


def test_sqlite_copy_rolls_back_replacement_when_copy_fails():
    source = _memory_sqlite_engine()
    target = _memory_sqlite_engine()
    Base.metadata.create_all(source)
    Base.metadata.create_all(target)
    source_session = sessionmaker(bind=source)()
    target_session = sessionmaker(bind=target)()
    source_session.add(Position(name="Imported", active=True))
    target_session.add(Position(name="Bootstrap", active=True))
    source_session.commit()
    target_session.commit()

    def fail_position_insert(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("INSERT INTO POSITIONS"):
            raise RuntimeError("simulated copy failure")

    event.listen(target, "before_cursor_execute", fail_position_insert)
    try:
        with pytest.raises(RuntimeError, match="simulated copy failure"):
            copy_data(source, target, replace_target=True)
    finally:
        event.remove(target, "before_cursor_execute", fail_position_insert)

    assert [position.name for position in target_session.query(Position).all()] == [
        "Bootstrap"
    ]
    source_session.close()
    target_session.close()
    source.dispose()
    target.dispose()
