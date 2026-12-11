"""
agent/sql_guard.py  -  decides whether a SQL string from the LLM may be run.

This is a CODE-level safety layer. It is not the only one: the database user should be
read-only, and sql_runner.py runs everything in a read-only transaction. If this file has a gap,
those layers still stop writes. (See docs/PHASE2_SQL_AGENT.md, section 5.)

How: instead of searching the text for words like "DELETE" (easy to fool with comments or
quotes), we PARSE the SQL into a tree with sqlglot, the same way PostgreSQL understands it, and
inspect the tree. Example tree for  SELECT COUNT(*) FROM public.users :
    Select
     ├─ Count(Star)
     └─ From
         └─ Table(name='users', db='public')
"""

# "sqlglot" = a SQL parser written in pure Python. "exp" holds the node types of the tree.
import sqlglot
from sqlglot import exp

from backend.agent.schema_context import ALLOWED_TABLES, HIDDEN_COLUMNS

# Very long SQL is suspicious and expensive to parse.
MAX_SQL_LENGTH = 5000

# The statement as a whole must be a query (reads only).
ALLOWED_ROOT_TYPES = (exp.Select, exp.Union, exp.Intersect, exp.Except)

# Node types that must not appear ANYWHERE, even nested inside a query.
# PostgreSQL allows e.g.  WITH x AS (DELETE FROM users RETURNING *) SELECT * FROM x
# getattr(...) skips names a given sqlglot version doesn't have.
FORBIDDEN_NODE_TYPES = tuple(
    node_type
    for node_type in (getattr(exp, name, None) for name in (
        "Insert", "Update", "Delete", "Merge",       # change data
        "Create", "Drop", "Alter", "AlterTable",     # change structure
        "Into",                                      # SELECT ... INTO new_table (creates a table)
        "Command",                                   # anything sqlglot couldn't fully parse
    ))
    if node_type is not None
)

# Function-name prefixes we block: server internals, file access, sleeping, remote connections,
# settings. e.g. pg_read_file(), pg_sleep(), dblink(), lo_import(), set_config()
BLOCKED_FUNCTION_PREFIXES = ("pg_", "dblink", "lo_", "set_config", "current_setting")


class SQLGuardError(Exception):
    """Raised when SQL is not allowed. The message is sent back to the LLM so it can fix the query."""


def _function_name(node: exp.Func) -> str:
    """Lower-case name of a function call node."""
    if isinstance(node, exp.Anonymous):     # a function sqlglot doesn't know, e.g. pg_sleep
        return str(node.name).lower()
    return node.sql_name().lower()          # a known function, e.g. COUNT -> "count"


def check_sql(sql: str) -> exp.Expression:
    """Raise SQLGuardError if `sql` is not allowed. Return the parsed tree if it is."""

    # ---- 1. Basic size checks
    if not sql or not sql.strip():
        raise SQLGuardError("Empty SQL.")
    if len(sql) > MAX_SQL_LENGTH:
        raise SQLGuardError(f"SQL is longer than {MAX_SQL_LENGTH} characters.")

    # ---- 2. Parse. parse() returns one tree per statement (separated by ';').
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except sqlglot.errors.SqlglotError as error:
        raise SQLGuardError(f"Could not parse the SQL: {error}")

    if len(statements) != 1:
        raise SQLGuardError("Exactly one SQL statement is allowed.")
    tree = statements[0]

    # ---- 3. Must be a query
    if not isinstance(tree, ALLOWED_ROOT_TYPES):
        raise SQLGuardError("Only SELECT queries are allowed (read-only).")

    # ---- 4. Nothing that writes, anywhere in the tree
    for node in tree.walk():                 # walk() visits every node of the tree
        if isinstance(node, FORBIDDEN_NODE_TYPES):
            raise SQLGuardError(f"'{type(node).__name__}' is not allowed; read-only queries only.")

    # ---- 5. Only allowed tables
    # Names defined in WITH ... AS (...) look like tables too, so allow those names.
    cte_names = {cte.alias.lower() for cte in tree.find_all(exp.CTE)}
    users_aliases = set()                    # every name the query uses for public.users

    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        schema = (table.db or "").lower()    # table.db = schema part, "" if not written
        if name in cte_names and not schema:
            continue
        if schema not in ("", "public") or name not in ALLOWED_TABLES:
            allowed = ", ".join(f"public.{t}" for t in sorted(ALLOWED_TABLES))
            raise SQLGuardError(f"Table '{table.sql()}' is not allowed. Allowed tables: {allowed}.")
        if name == "users":
            users_aliases.add(table.alias_or_name.lower())

    # ---- 6. Hidden columns
    hidden_names = {column for _, column in HIDDEN_COLUMNS}
    for column in tree.find_all(exp.Column):
        if column.name.lower() in hidden_names:
            raise SQLGuardError(f"Column '{column.name}' is not available.")
        # A bare table alias used as a value (e.g. row_to_json(u)) would include every column.
        if not column.table and column.name.lower() in users_aliases:
            raise SQLGuardError("Selecting whole user rows is not allowed; list the columns you need.")

    # SELECT * (or users.*) on users would include password_hash, so require explicit columns.
    # COUNT(*) only counts rows and reveals no column values, so it stays allowed.
    real_stars = [s for s in tree.find_all(exp.Star) if not isinstance(s.parent, exp.Count)]
    if users_aliases and real_stars:
        raise SQLGuardError("Do not use * with public.users; list the columns you need "
                            "(e.g. id, email, node_id). COUNT(*) is fine.")

    # ---- 7. Dangerous functions
    for function in tree.find_all(exp.Func):
        name = _function_name(function)
        if name.startswith(BLOCKED_FUNCTION_PREFIXES):
            raise SQLGuardError(f"Function '{name}' is not allowed.")

    return tree
