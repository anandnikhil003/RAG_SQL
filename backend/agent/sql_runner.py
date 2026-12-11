"""
agent/sql_runner.py  -  runs ALLOWED SQL on PostgreSQL and packages the result.

Safety rules applied to every query:
  1. sql_guard.check_sql() must accept it first.
  2. The transaction is READ ONLY: PostgreSQL itself refuses any write.
  3. statement_timeout: PostgreSQL cancels the query after a few seconds.
  4. At most MAX_ROWS rows are returned, and long text cells are shortened.
  5. Everything is rolled back at the end (nothing is ever saved).
"""

# "time" measures how long the query took.
import time

# "dataclass" for a small result container. "field(default_factory=list)" = fresh empty list.
from dataclasses import dataclass, field

# "date"/"datetime"/"Decimal": types PostgreSQL values can arrive as; we turn them into text/numbers.
from datetime import date, datetime
from decimal import Decimal

import psycopg2

from backend.agent.sql_guard import check_sql
from backend.database import get_agent_connection

MAX_ROWS = 100                 # never hand more rows than this to the LLM
MAX_CELL_CHARS = 500           # shorten long text values (e.g. document content)
STATEMENT_TIMEOUT_MS = 5000    # PostgreSQL cancels queries running longer than 5 seconds


class SQLExecutionError(Exception):
    """The database rejected or cancelled the query. Message goes back to the LLM to fix it."""


@dataclass
class QueryResult:
    sql: str
    columns: list[str] = field(default_factory=list)
    rows: list[list] = field(default_factory=list)
    truncated: bool = False    # True if there were more than MAX_ROWS rows
    elapsed_ms: int = 0

    def to_text(self) -> str:
        """Compact text version for the LLM:  col1 | col2  then one line per row."""
        if not self.rows:
            return f"Columns: {' | '.join(self.columns)}\n(0 rows)"
        lines = [" | ".join(self.columns)]
        for row in self.rows:
            lines.append(" | ".join("NULL" if v is None else str(v) for v in row))
        if self.truncated:
            lines.append(f"(only the first {MAX_ROWS} rows are shown)")
        return "\n".join(lines)


def _clean_value(value):
    """Turn one database value into something simple (JSON-friendly, short)."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()               # date(2026, 11, 1) -> "2026-11-01"
    if isinstance(value, Decimal):
        return float(value)                    # Decimal("12.50") -> 12.5
    if isinstance(value, (bytes, memoryview)):
        return "<binary data>"
    if isinstance(value, str) and len(value) > MAX_CELL_CHARS:
        return value[:MAX_CELL_CHARS] + "..."
    return value                               # int, float, bool, None, short str


def execute_readonly(sql: str) -> QueryResult:
    """Run SQL in a read-only, time-limited transaction. Does NOT call the guard.

    Kept separate so the test script can prove the database itself blocks writes.
    Normal code must use run_sql() below.
    """
    conn = get_agent_connection()
    try:
        # Every transaction on this connection now starts with "BEGIN READ ONLY".
        conn.set_session(readonly=True)

        start = time.perf_counter()
        with conn.cursor() as cur:
            # SET LOCAL = only for this transaction. Value in milliseconds.
            cur.execute("SET LOCAL statement_timeout = %s", (STATEMENT_TIMEOUT_MS,))
            cur.execute(sql)

            if cur.description is None:        # the statement returned no table of results
                return QueryResult(sql=sql)

            columns = [d[0] for d in cur.description]
            # Ask for ONE more row than allowed: if it exists, we know the result was cut off.
            raw_rows = cur.fetchmany(MAX_ROWS + 1)

        elapsed_ms = round((time.perf_counter() - start) * 1000)
        truncated = len(raw_rows) > MAX_ROWS
        rows = [[_clean_value(v) for v in row] for row in raw_rows[:MAX_ROWS]]
        return QueryResult(sql=sql, columns=columns, rows=rows, truncated=truncated, elapsed_ms=elapsed_ms)

    except psycopg2.errors.QueryCanceled:
        raise SQLExecutionError(f"Query took longer than {STATEMENT_TIMEOUT_MS} ms and was cancelled.")
    except psycopg2.Error as error:
        # pgerror = PostgreSQL's own message, e.g. 'column "nmae" does not exist'.
        message = (error.pgerror or str(error)).strip()
        raise SQLExecutionError(f"Database error: {message}")
    finally:
        try:
            conn.rollback()                    # read-only anyway; make sure nothing is kept
        except psycopg2.Error:
            pass                               # connection already broken: nothing to undo
        conn.close()


def run_sql(sql: str) -> QueryResult:
    """The function the agent uses: guard first, then execute. Raises SQLGuardError or SQLExecutionError."""
    check_sql(sql)
    return execute_readonly(sql)
