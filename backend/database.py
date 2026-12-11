"""
database.py  -  the ONLY file that knows how to connect to PostgreSQL.

Two kinds of connection:
  get_connection()        the normal app user (sign-up/login need to INSERT and SELECT)
  get_agent_connection()  for the SQL agent: should be a READ-ONLY database user
"""

# "psycopg2" is the library that speaks to PostgreSQL from Python.
import psycopg2

# Our settings module (it has already loaded .env).
from backend import config


def _connect(user: str, password: str):
    """Shared connection code. The underscore means 'internal: use the functions below'."""
    return psycopg2.connect(
        host=config.require("DB_HOST"),                  # required: clear error if missing
        port=int(config.get("DB_PORT", "5432")),         # optional: defaults to 5432
        dbname=config.get("DB_NAME", "Toyota"),          # optional: defaults to "Toyota"
        user=user,
        password=password,
        connect_timeout=10,                              # give up after 10 seconds
    )


def get_connection():
    """Connection for the normal app (the caller must close it)."""
    return _connect(
        user=config.get("DB_USER", "backend_dev"),
        password=config.require("DB_PASSWORD"),
    )


# Remember whether we already printed the fallback warning (so it appears once, not per query).
_warned_about_agent_user = False


def get_agent_connection():
    """Connection for the SQL agent.

    Uses AGENT_DB_USER / AGENT_DB_PASSWORD (a read-only user from the DB admin) when set.
    Otherwise falls back to the normal app user, and warns: that user can write, so the only
    protection left is the read-only transaction in agent/sql_runner.py.
    """
    global _warned_about_agent_user                      # we change the module-level variable

    user = config.get("AGENT_DB_USER")
    password = config.get("AGENT_DB_PASSWORD")
    if user and password:
        return _connect(user, password)

    if not _warned_about_agent_user:
        print("WARNING: AGENT_DB_USER not set - SQL agent is using the normal app DB user. "
              "Use a read-only user before working with real data.")
        _warned_about_agent_user = True
    return get_connection()
