"""
Alembic Migration Environment for E-CIE.

Reads the PostgreSQL connection URI dynamically from `app.core.config.get_settings()`
(so no credentials are ever stored in `alembic.ini`) and excludes analytical views
(`v_*`) from autogenerate diffs.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.db.base import Base
import app.db.models  # noqa: F401  (register ORM models on Base.metadata)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Protect pre-existing PostgreSQL analytical views from autogenerate drop suggestions
IGNORED_VIEWS = {
    "v_cleaned_reviews",
    "v_powerbi_category_store",
    "v_powerbi_rating_trends",
    "v_powerbi_price_vs_rating",
}


def include_object(obj, name, type_, reflected, compare_to):
    if type_ == "table" and name in IGNORED_VIEWS:
        return False
    return True


def _get_url() -> str:
    return get_settings().database_url


def run_migrations_offline() -> None:
    """Runs migrations in offline mode without creating a live DB engine."""
    context.configure(
        url=_get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Runs migrations in online mode using the configured database URL."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _get_url().replace("%", "%%")

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
