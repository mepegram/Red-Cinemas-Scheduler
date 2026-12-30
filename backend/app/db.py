import os

from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import settings


def normalize_database_url(database_url: str) -> URL:
    url = make_url(database_url)
    if url.drivername in {"postgres", "postgresql"}:
        return url.set(drivername="postgresql+psycopg")
    return url


database_url = normalize_database_url(settings.database_url)
connect_args = {"check_same_thread": False} if database_url.get_backend_name() == "sqlite" else {}
if os.getenv("VERCEL", "").lower() in {"1", "true"}:
    engine = create_engine(
        database_url,
        connect_args=connect_args,
        poolclass=NullPool,
        pool_pre_ping=True,
    )
else:
    engine = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_recycle=300,
    )
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _rebuild_employee_profiles(cursor) -> None:
    cursor.execute(
        """
        CREATE TABLE employee_profiles_optional (
            id INTEGER NOT NULL PRIMARY KEY,
            first_name VARCHAR(100) NOT NULL,
            last_name VARCHAR(100) NOT NULL,
            employee_id VARCHAR(50),
            email VARCHAR(255),
            phone VARCHAR(30),
            employment_status VARCHAR(30) NOT NULL,
            preferred_weekly_hours INTEGER,
            hourly_pay_rate NUMERIC(10, 2),
            active BOOLEAN NOT NULL,
            created_at DATETIME NOT NULL
        )
        """
    )
    cursor.execute(
        """
        INSERT INTO employee_profiles_optional (
            id, first_name, last_name, employee_id, email, phone,
            employment_status, preferred_weekly_hours, hourly_pay_rate,
            active, created_at
        )
        SELECT
            id, first_name, last_name, employee_id, email, phone,
            employment_status, preferred_weekly_hours, hourly_pay_rate,
            active, created_at
        FROM employee_profiles
        """
    )
    cursor.execute("DROP TABLE employee_profiles")
    cursor.execute("ALTER TABLE employee_profiles_optional RENAME TO employee_profiles")
    cursor.execute(
        "CREATE UNIQUE INDEX ix_employee_profiles_employee_id "
        "ON employee_profiles (employee_id)"
    )
    cursor.execute(
        "CREATE UNIQUE INDEX ix_employee_profiles_email "
        "ON employee_profiles (email)"
    )


def _rebuild_users(cursor) -> None:
    cursor.execute(
        """
        CREATE TABLE users_optional (
            id INTEGER NOT NULL PRIMARY KEY,
            username VARCHAR(100) NOT NULL,
            email VARCHAR(255),
            password_hash VARCHAR(255) NOT NULL,
            role VARCHAR(8) NOT NULL,
            active BOOLEAN NOT NULL,
            employee_profile_id INTEGER,
            UNIQUE (employee_profile_id),
            FOREIGN KEY(employee_profile_id) REFERENCES employee_profiles (id)
        )
        """
    )
    cursor.execute(
        """
        INSERT INTO users_optional (
            id, username, email, password_hash, role, active, employee_profile_id
        )
        SELECT
            id, username, email, password_hash, role, active, employee_profile_id
        FROM users
        """
    )
    cursor.execute("DROP TABLE users")
    cursor.execute("ALTER TABLE users_optional RENAME TO users")
    cursor.execute("CREATE UNIQUE INDEX ix_users_username ON users (username)")
    cursor.execute("CREATE UNIQUE INDEX ix_users_email ON users (email)")


def _rebuild_shifts(cursor) -> None:
    cursor.execute(
        """
        CREATE TABLE shifts_optional_employee (
            id INTEGER NOT NULL PRIMARY KEY,
            schedule_id INTEGER NOT NULL,
            employee_profile_id INTEGER,
            position_id INTEGER NOT NULL,
            starts_at DATETIME NOT NULL,
            ends_at DATETIME NOT NULL,
            created_at DATETIME NOT NULL,
            FOREIGN KEY(schedule_id) REFERENCES schedules (id) ON DELETE CASCADE,
            FOREIGN KEY(employee_profile_id) REFERENCES employee_profiles (id),
            FOREIGN KEY(position_id) REFERENCES positions (id)
        )
        """
    )
    cursor.execute(
        """
        INSERT INTO shifts_optional_employee (
            id, schedule_id, employee_profile_id, position_id,
            starts_at, ends_at, created_at
        )
        SELECT
            id, schedule_id, employee_profile_id, position_id,
            starts_at, ends_at, created_at
        FROM shifts
        """
    )
    cursor.execute("DROP TABLE shifts")
    cursor.execute("ALTER TABLE shifts_optional_employee RENAME TO shifts")


def migrate_nullable_fields(database_engine: Engine = engine) -> None:
    inspector = inspect(database_engine)
    required_fields: dict[str, list[str]] = {}
    for table, optional_fields in (
        ("employee_profiles", ("employee_id", "email")),
        ("users", ("email",)),
        ("shifts", ("employee_profile_id",)),
    ):
        if not inspector.has_table(table):
            continue
        columns = {column["name"]: column for column in inspector.get_columns(table)}
        required = [
            name for name in optional_fields
            if name in columns and not columns[name]["nullable"]
        ]
        if required:
            required_fields[table] = required
    if not required_fields:
        return

    if database_engine.dialect.name == "postgresql":
        with database_engine.begin() as connection:
            for table, fields in required_fields.items():
                for name in fields:
                    connection.exec_driver_sql(
                        f"ALTER TABLE {table} ALTER COLUMN {name} DROP NOT NULL"
                    )
        return

    if database_engine.dialect.name != "sqlite":
        raise RuntimeError(
            f"Nullable-field migration is unsupported for {database_engine.dialect.name}"
        )

    connection = database_engine.raw_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=OFF")
        cursor.execute("BEGIN IMMEDIATE")
        if "employee_profiles" in required_fields:
            _rebuild_employee_profiles(cursor)
        if "users" in required_fields:
            _rebuild_users(cursor)
        if "shifts" in required_fields:
            _rebuild_shifts(cursor)
        connection.commit()
    finally:
        if connection.in_transaction:
            connection.rollback()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
        connection.close()


def migrate_employee_invitation_roles(database_engine: Engine = engine) -> None:
    inspector = inspect(database_engine)
    if not inspector.has_table("employee_invitations"):
        return
    columns = {
        column["name"]
        for column in inspector.get_columns("employee_invitations")
    }
    if "role" in columns:
        return
    if database_engine.dialect.name not in {"postgresql", "sqlite"}:
        raise RuntimeError(
            "Manager invitation role migration is unsupported for "
            f"{database_engine.dialect.name}"
        )
    with database_engine.begin() as connection:
        connection.exec_driver_sql(
            "ALTER TABLE employee_invitations "
            "ADD COLUMN role VARCHAR(8) NOT NULL DEFAULT 'EMPLOYEE'"
        )


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
