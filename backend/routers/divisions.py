"""
routers/divisions.py  -  endpoints about divisions (rows of public.org_nodes).
"""

# "APIRouter" = a mini-app holding a group of endpoints; main.py plugs it into the real app.
# "HTTPException" = send an error status (e.g. 500) back to the browser.
from fastapi import APIRouter, HTTPException

# Imported only so we can catch database errors (psycopg2.Error).
import psycopg2

from backend.database import get_connection

# prefix="/api" -> every path below automatically starts with /api.
# tags=[...]    -> groups these endpoints together on the /docs test page.
router = APIRouter(prefix="/api", tags=["divisions"])


@router.get("/divisions")
def list_divisions():
    """Return all divisions so the sign-up dropdown can be filled."""
    conn = get_connection()          # open a connection to PostgreSQL
    try:
        with conn.cursor() as cur:   # a "cursor" is the object that runs SQL
            cur.execute("SELECT id, name FROM public.org_nodes ORDER BY id")
            rows = cur.fetchall()    # e.g. [(1, 'Board of Directors'), (2, 'North Division'), ...]
        # Tuples -> dictionaries, because those become clean JSON for the browser.
        return [{"id": row[0], "name": row[1]} for row in rows]
    except psycopg2.Error as error:
        print("Database error in /api/divisions:", error)   # shown in YOUR terminal only
        raise HTTPException(status_code=500, detail="Could not load divisions.")
    finally:
        conn.close()                 # always close the connection, even after an error
