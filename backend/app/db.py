"""
app/db.py
Owner: Girish (Module 1 - Admin & Auth)

PostgreSQL database connection helper and transaction context manager using psycopg2.

NOTE ON CONCURRENCY & ISOLATION LEVELS:
Our concurrency demos (lost update, dirty read, non-repeatable read, phantom read,
deadlock, and double close) need explicit control over SQL transaction isolation
levels (READ COMMITTED, REPEATABLE READ, SERIALIZABLE) and row locking (FOR UPDATE).
The Supabase JS client connects over HTTP/REST and cannot set session isolation levels
or maintain an open transaction with row locks across multiple steps.
Using psycopg2 with run_in_transaction() gives us full database-level control.
"""

from contextlib import contextmanager
import threading
import psycopg2
from psycopg2 import pool as pg_pool
from psycopg2.extras import RealDictCursor
from app.config import Config

_pool_lock = threading.Lock()
_connection_pool = None
_pool_dsn = None


def _get_pool():
    """Lazily initialize and return a thread-safe psycopg2 connection pool."""
    global _connection_pool, _pool_dsn
    dsn = Config.DATABASE_URL
    if not dsn:
        raise RuntimeError("DATABASE_URL is not configured in backend/.env")

    with _pool_lock:
        if _connection_pool is None or _pool_dsn != dsn:
            if _connection_pool is not None:
                try:
                    _connection_pool.closeall()
                except Exception:
                    pass
            _connection_pool = pg_pool.ThreadedConnectionPool(
                minconn=1,
                maxconn=10,
                dsn=dsn,
                connect_timeout=10,
                keepalives=1,
                keepalives_idle=30,
                keepalives_interval=10,
                keepalives_count=5,
            )
            _pool_dsn = dsn
        return _connection_pool


def get_connection():
    """
    Opens and returns a new psycopg2 connection using DATABASE_URL.
    Raises RuntimeError if DATABASE_URL is not configured.
    """
    if not Config.DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured in backend/.env")
    return psycopg2.connect(
        Config.DATABASE_URL,
        connect_timeout=10,
        keepalives=1,
        keepalives_idle=30,
        keepalives_interval=10,
        keepalives_count=5,
    )


def _acquire_healthy_connection(db_pool, isolation_level):
    """Acquire an open, reset connection from the pool, discarding stale sockets."""
    last_err = None
    for _ in range(2):
        conn = db_pool.getconn()
        try:
            if conn.closed:
                db_pool.putconn(conn, close=True)
                continue
            # Clear any leftover transaction state before configuring session isolation
            conn.rollback()
            conn.set_session(isolation_level=isolation_level.upper(), autocommit=False)
            return conn
        except (psycopg2.OperationalError, psycopg2.InterfaceError) as err:
            last_err = err
            try:
                db_pool.putconn(conn, close=True)
            except Exception:
                pass
    if last_err:
        raise last_err
    raise psycopg2.OperationalError("Could not acquire a healthy PostgreSQL connection")


@contextmanager
def run_in_transaction(isolation_level="READ COMMITTED"):
    """
    Context manager that:
    1. Borrows a pooled database connection (avoiding repeated TCP/SSL handshakes).
    2. Sets the transaction isolation level (e.g. 'READ COMMITTED', 'REPEATABLE READ', 'SERIALIZABLE').
    3. Yields a cursor returning dict-style rows (RealDictCursor).
    4. Commits on successful completion of the block.
    5. Rolls back if an exception occurs.
    6. Returns the healthy connection to the pool (or closes it if broken).
    """
    db_pool = _get_pool()
    conn = _acquire_healthy_connection(db_pool, isolation_level)
    drop_conn = False
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        conn.commit()
    except (psycopg2.OperationalError, psycopg2.InterfaceError):
        drop_conn = True
        try:
            if not conn.closed:
                conn.rollback()
        except Exception:
            pass
        raise
    except Exception:
        try:
            if not conn.closed:
                conn.rollback()
        except Exception:
            drop_conn = True
        raise
    finally:
        try:
            db_pool.putconn(conn, close=drop_conn or bool(conn.closed))
        except Exception:
            pass
