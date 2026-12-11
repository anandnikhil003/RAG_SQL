"""
routers/auth.py  -  sign-up and login endpoints.

Data flow for sign-up:
  Browser form --(JSON)--> POST /api/signup --> validate --> hash password --> INSERT into public.users
Data flow for login:
  Browser form --(JSON)--> POST /api/login --> find user by email --> check password hash --> yes/no
"""

from fastapi import APIRouter, HTTPException
import psycopg2

from backend.database import get_connection
from backend.schemas import SignupRequest, LoginRequest
from backend.security import hash_password, verify_password, DUMMY_HASH

router = APIRouter(prefix="/api", tags=["auth"])


# ---------------------------------------------------------------- SIGN-UP
# "data: SignupRequest" -> FastAPI reads the JSON body and validates it BEFORE our code runs.
@router.post("/signup")
def signup(data: SignupRequest):
    """Create a user: store email, hashed password and the chosen division's node_id."""

    email = data.email.lower()       # store emails lower-case

    # Turn the typed password into a hash. (Plain password is never stored or printed.)
    try:
        password_hash = hash_password(data.password)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    conn = get_connection()
    try:
        # "with conn:" = one transaction: COMMIT if all succeeds, ROLLBACK on any error.
        with conn:
            with conn.cursor() as cur:

                # 1) Does the chosen division exist? (Never trust the browser.)
                #    "%s" placeholders let psycopg2 insert values SAFELY (no SQL injection).
                cur.execute("SELECT name FROM public.org_nodes WHERE id = %s", (data.node_id,))
                division = cur.fetchone()          # one row, or None
                if division is None:
                    raise HTTPException(status_code=400, detail="Unknown division.")

                # 2) Is the email already taken?
                cur.execute("SELECT 1 FROM public.users WHERE email = %s", (email,))
                if cur.fetchone() is not None:
                    raise HTTPException(status_code=409, detail="This email is already registered.")

                # 3) Insert with the NEXT id chosen by us: biggest id + 1 (COALESCE -> 1 if empty).
                #    "RETURNING id" tells us which number was used.
                cur.execute(
                    """
                    INSERT INTO public.users (id, email, password_hash, node_id)
                    SELECT COALESCE(MAX(id), 0) + 1, %s, %s, %s
                    FROM public.users
                    RETURNING id
                    """,
                    (email, password_hash, data.node_id),
                )
                new_user_id = cur.fetchone()[0]

        # Never send the password or hash back.
        return {
            "message": "User created successfully.",
            "user_id": new_user_id,
            "email": email,
            "division": division[0],
            "node_id": data.node_id,
        }

    except HTTPException:
        raise                                      # our own errors above: pass through as-is
    except psycopg2.errors.UniqueViolation:
        # Two sign-ups at the same instant got the same id. Nothing was saved, so retry is safe.
        raise HTTPException(status_code=409, detail="Please try again.")
    except psycopg2.Error as error:
        print("Database error in /api/signup:", error)
        raise HTTPException(status_code=500, detail="Database error. Check the server terminal.")
    finally:
        conn.close()


# ---------------------------------------------------------------- LOGIN
@router.post("/login")
def login(data: LoginRequest):
    """Check email + password. SIMPLE version: no session/token yet, we just answer yes/no."""

    email = data.email.lower()

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            # Find the user AND the division name in one query (LEFT JOIN with org_nodes).
            cur.execute(
                """
                SELECT u.id, u.email, u.password_hash, o.name
                FROM public.users u
                LEFT JOIN public.org_nodes o ON o.id = u.node_id
                WHERE u.email = %s
                """,
                (email,),
            )
            row = cur.fetchone()    # (id, email, password_hash, division_name) or None
    except psycopg2.Error as error:
        print("Database error in /api/login:", error)
        raise HTTPException(status_code=500, detail="Database error. Check the server terminal.")
    finally:
        conn.close()

    # Unknown email -> still check against a fake hash, so both cases take similar time.
    stored_hash = row[2] if row is not None else DUMMY_HASH
    password_ok = verify_password(data.password, stored_hash)

    # SAME message for "no such email" and "wrong password" (doesn't reveal who is registered).
    if row is None or not password_ok:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    return {
        "message": "Login successful.",
        "user_id": row[0],
        "email": row[1],
        "division": row[3],
    }
