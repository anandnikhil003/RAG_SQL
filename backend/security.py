"""
security.py  -  everything related to passwords.

We NEVER store the password the user typed. We store a "hash": a scrambled value that
cannot be turned back into the password. Later, to check a login, we hash the typed
password again and compare (that part comes in a later phase).
"""

# "bcrypt" is the hashing library. It adds a random "salt" automatically, so two users
# with the same password still get different hashes.
import bcrypt


def hash_password(plain_password: str) -> str:
    """Turn 'MyPassword1' into something like '$2b$12$abc...' (60 characters)."""

    # Hashing works on bytes (raw data), not on text, so we convert the text first.
    password_bytes = plain_password.encode("utf-8")

    # bcrypt can only handle the first 72 bytes. Better to reject than to silently cut.
    if len(password_bytes) > 72:
        raise ValueError("Password is too long (max 72 bytes).")

    # gensalt() creates the random salt; hashpw() mixes salt + password into the hash.
    hashed_bytes = bcrypt.hashpw(password_bytes, bcrypt.gensalt())

    # The database column holds text, so convert the bytes back to a string.
    return hashed_bytes.decode("utf-8")


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Return True if plain_password matches the hash saved in the database.

    A hash can't be reversed, so to check a login we hash the typed password again
    (bcrypt reads the salt out of stored_hash) and compare the two results.
    """
    try:
        # checkpw(typed_password_bytes, stored_hash_bytes) -> True or False
        return bcrypt.checkpw(plain_password.encode("utf-8"), stored_hash.encode("utf-8"))
    except ValueError:
        # Raised if the stored value is not a valid bcrypt hash, or the password is over
        # 72 bytes. In both cases the login simply fails.
        return False


# A fake but valid hash. login() checks against it when the email doesn't exist, so
# "unknown email" takes about as long as "wrong password" (hard to tell them apart by timing).
DUMMY_HASH = hash_password("not-a-real-password")
