import argparse
from sqlalchemy import Integer, create_engine, func, inspect, select, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.pool import NullPool

from app import models as _models
from app.core.config import settings
from app.db import Base, normalize_database_url


BATCH_SIZE = 500
IGNORED_SOURCE_TABLES = {"alembic_version"}


def _application_tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - IGNORED_SOURCE_TABLES


def _validate_schema(source_engine: Engine, target_engine: Engine) -> None:
    expected_tables = set(Base.metadata.tables)
    source_tables = _application_tables(source_engine)
    target_tables = _application_tables(target_engine)
    if source_tables != expected_tables:
        missing = sorted(expected_tables - source_tables)
        unexpected = sorted(source_tables - expected_tables)
        raise RuntimeError(
            f"SQLite schema does not match the current application models "
            f"(missing tables: {missing}; unexpected tables: {unexpected})."
        )
    if not expected_tables.issubset(target_tables):
        missing = sorted(expected_tables - target_tables)
        raise RuntimeError(
            f"Target database is missing migrated tables: {missing}. "
            "Run `alembic upgrade head` first."
        )

    for table in Base.metadata.sorted_tables:
        expected_columns = set(table.columns.keys())
        source_columns = {
            column["name"] for column in inspect(source_engine).get_columns(table.name)
        }
        target_columns = {
            column["name"] for column in inspect(target_engine).get_columns(table.name)
        }
        if source_columns != expected_columns or not expected_columns.issubset(target_columns):
            raise RuntimeError(f"Column mismatch found in table {table.name!r}.")


def _row_counts(engine: Engine) -> dict[str, int]:
    counts: dict[str, int] = {}
    with engine.connect() as connection:
        for table in Base.metadata.sorted_tables:
            counts[table.name] = connection.execute(
                select(func.count()).select_from(table)
            ).scalar_one()
    return counts


def _reset_postgres_sequences(connection: Connection) -> None:
    if connection.dialect.name != "postgresql":
        return
    for table in Base.metadata.sorted_tables:
        primary_keys = list(table.primary_key.columns)
        if len(primary_keys) != 1 or not isinstance(primary_keys[0].type, Integer):
            continue
        column = primary_keys[0]
        maximum = connection.execute(
            select(func.max(column)).select_from(table)
        ).scalar_one()
        if maximum is not None:
            connection.execute(
                text(
                    "SELECT setval(pg_get_serial_sequence(:table_name, :column_name), "
                    ":maximum, true)"
                ),
                {
                    "table_name": table.name,
                    "column_name": column.name,
                    "maximum": maximum,
                },
            )


def copy_data(
    source_engine: Engine,
    target_engine: Engine,
    *,
    replace_target: bool = False,
) -> dict[str, int]:
    if source_engine.dialect.name != "sqlite":
        raise ValueError("The source database must be SQLite.")
    if target_engine.dialect.name not in {"postgresql", "sqlite"}:
        raise ValueError("The target database must be PostgreSQL.")
    _validate_schema(source_engine, target_engine)

    source_counts = _row_counts(source_engine)
    target_counts = _row_counts(target_engine)
    populated_tables = sorted(
        table for table, row_count in target_counts.items() if row_count
    )
    if populated_tables and not replace_target:
        raise RuntimeError(
            "The target database is not empty; no rows were copied. "
            f"Tables with existing rows: {populated_tables}"
        )

    with source_engine.connect() as source_connection:
        with target_engine.begin() as target_connection:
            if replace_target:
                for table in reversed(Base.metadata.sorted_tables):
                    target_connection.execute(table.delete())
            for table in Base.metadata.sorted_tables:
                result = source_connection.execution_options(
                    stream_results=True
                ).execute(select(table))
                rows = result.mappings()
                while batch := rows.fetchmany(BATCH_SIZE):
                    target_connection.execute(
                        table.insert(),
                        [dict(row) for row in batch],
                    )
            _reset_postgres_sequences(target_connection)
    return source_counts


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Copy all current application data from SQLite to PostgreSQL."
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Perform the copy. Without this flag, only print source row counts.",
    )
    parser.add_argument(
        "--replace-target",
        action="store_true",
        help="Replace existing application rows in the target instead of requiring it to be empty.",
    )
    args = parser.parse_args()

    source_url = settings.sqlite_source_url
    target_url = settings.database_url_unpooled
    if not target_url:
        raise SystemExit("Set DATABASE_URL_UNPOOLED to the Neon direct connection string.")

    source_database_url = normalize_database_url(source_url)
    target_database_url = normalize_database_url(target_url)
    source_connect_args = (
        {"check_same_thread": False}
        if source_database_url.get_backend_name() == "sqlite"
        else {}
    )
    source_engine = create_engine(source_database_url, connect_args=source_connect_args)
    target_engine = create_engine(target_database_url, poolclass=NullPool)
    try:
        if source_engine.dialect.name != "sqlite":
            raise SystemExit("SQLITE_SOURCE_URL must refer to a SQLite database.")
        if target_engine.dialect.name != "postgresql":
            raise SystemExit("DATABASE_URL_UNPOOLED must refer to PostgreSQL.")
        _validate_schema(source_engine, target_engine)
        counts = _row_counts(source_engine)
        target_counts = _row_counts(target_engine)
        populated = sorted(name for name, count in target_counts.items() if count)
        if populated and not args.replace_target:
            raise SystemExit(
                "Target is not empty; no data was copied. "
                f"Existing application rows are in: {populated}"
            )
        print(f"SQLite source row counts: {counts}")
        if args.replace_target:
            print(f"Neon target row counts before replacement: {target_counts}")
            print("Replacement preview only; no rows have been changed.")
        if args.execute:
            if args.replace_target and input(
                "This will replace all application rows in Neon. Type REPLACE to continue: "
            ) != "REPLACE":
                raise SystemExit("Cancelled; no rows were changed.")
            copy_data(source_engine, target_engine, replace_target=args.replace_target)
            print("Copy completed. The SQLite source was not modified.")
        else:
            print("Dry run only. Add --execute to copy.")
    finally:
        source_engine.dispose()
        target_engine.dispose()


if __name__ == "__main__":
    main()
