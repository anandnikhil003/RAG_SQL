"""
main.py  -  creates the backend app and plugs in the pieces. No endpoint logic lives here.

Where things are:
  config.py           settings from .env
  database.py         PostgreSQL connection
  security.py         password hashing
  schemas.py          shape of incoming JSON
  routers/            endpoints, one file per topic
  llm/                connection to the LLM providers (Azure OpenAI)

Run from the project root:  python -m uvicorn backend.main:app --reload
"""

# "FastAPI" creates the app.
from fastapi import FastAPI

# "CORSMiddleware" adds "this frontend address is allowed" headers to every reply.
# Needed because the frontend (port 5500) and backend (port 8000) are different addresses.
from fastapi.middleware.cors import CORSMiddleware

from backend import config
from backend.routers import auth, chat, divisions

# This object IS the backend application. uvicorn runs it.
app = FastAPI(title="Toyota Backend")

# ---------------------------------------------------------------- CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.FRONTEND_ORIGINS,   # only these frontend addresses (never "*")
    allow_methods=["GET", "POST"],           # the only request types our API uses
    allow_headers=["Content-Type"],          # the frontend sends JSON
)

# ---------------------------------------------------------------- ROUTERS
# Each router brings its own group of /api/... endpoints.
app.include_router(divisions.router)
app.include_router(auth.router)
app.include_router(chat.router)
