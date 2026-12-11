"""
config.py  -  the ONE place that reads settings from the .env file.

Every other backend file asks this module for settings instead of reading .env itself.
Benefit: if a setting is missing or renamed, there is exactly one file to look at.
"""

# "os" gives access to environment variables (where load_dotenv puts the .env values).
import os

# "load_dotenv" reads the .env file and copies each NAME=value line into the environment.
from dotenv import load_dotenv

# Project root = two folders up from this file:  backend/config.py -> backend -> project root.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Read <project root>/.env once, when this module is first imported.
# override=True: values in .env win over any same-named variables already set in Windows.
load_dotenv(os.path.join(PROJECT_ROOT, ".env"), override=True)


def get(name: str, default: str | None = None) -> str | None:
    """Return a setting, or `default` if it is missing or empty."""
    value = os.environ.get(name, "").strip()
    return value if value else default


def require(name: str) -> str:
    """Return a setting that MUST exist; stop with a clear message if it doesn't."""
    value = get(name)
    if value is None:
        # RuntimeError stops the program. The message names the setting, never a value.
        raise RuntimeError(f"Missing setting '{name}' in .env")
    return value


# ---------------------------------------------------------------- FRONTEND / CORS
# Which frontend addresses may call the backend (comma separated in .env).
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in get("FRONTEND_ORIGINS", "http://127.0.0.1:5500,http://localhost:5500").split(",")
    if origin.strip()
]
