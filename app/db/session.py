"""
SQLAlchemy Engine, Session Pool, and Transaction Management for E-CIE.
"""

from contextlib import contextmanager
from typing import Dict, Generator, Iterator, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("app.db")

_engine: Optional[Engine] = None
_session_factory: Optional[sessionmaker[Session]] = None


def build_engine(database_url: str, *, echo: bool = False) -> Engine:
    """Creates a SQLAlchemy engine with safe pooling defaults."""
    if database_url.startswith("sqlite"):
        return create_engine(
            database_url,
            echo=echo,
            connect_args={"check_same_thread": False},
        )
    return create_engine(
        database_url,
        echo=echo,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_recycle=1800,
        connect_args={"connect_timeout": 5},
    )


def init_db(database_url: Optional[str] = None, *, echo: bool = False) -> Engine:
    """Initializes (or re-initializes) the shared SQLAlchemy engine and session factory."""
    global _engine, _session_factory
    url = database_url or get_settings().database_url
    if _engine is not None:
        _engine.dispose()
    _engine = build_engine(url, echo=echo)
    _session_factory = sessionmaker(
        bind=_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )
    return _engine


def get_engine() -> Engine:
    """Returns the active shared engine, initializing lazily if needed."""
    global _engine
    if _engine is None:
        init_db()
    assert _engine is not None
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Returns the active sessionmaker, initializing lazily if needed."""
    global _session_factory
    if _session_factory is None:
        init_db()
    assert _session_factory is not None
    return _session_factory


def dispose_db() -> None:
    """Disposes the active connection pool gracefully on shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
        logger.info("SQLAlchemy database connection pool disposed.")
    _engine = None
    _session_factory = None


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding a transactional SQLAlchemy Session.

    Rolls back automatically on unhandled exceptions and always closes the session.
    """
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def session_scope(factory: Optional[sessionmaker[Session]] = None) -> Iterator[Session]:
    """Context manager for CLI scripts providing commit/rollback transaction safety."""
    maker = factory or get_session_factory()
    session = maker()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_db_connectivity(engine: Optional[Engine] = None) -> Dict[str, object]:
    """Runs a lightweight `SELECT 1` connectivity check using the shared engine."""
    target_engine = engine or get_engine()
    try:
        with target_engine.connect() as conn:
            result = conn.execute(text("SELECT 1;")).scalar()
            return {"status": "ok" if result == 1 else "error"}
    except Exception as exc:
        logger.warning("Database connectivity check failed: %s", exc)
        return {"status": "unavailable", "detail": type(exc).__name__}
