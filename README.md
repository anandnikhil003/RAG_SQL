# Natural-language SQL agent over PostgreSQL

A web app where you ask a question in plain English, an LLM writes the SQL, the backend validates
and runs it read-only against PostgreSQL, and the answer comes back in plain English — with the
SQL shown so every number can be checked.

Also includes sign-up and login against the same database.

## Architecture

```
Browser (port 5500)  --HTTP/JSON-->  FastAPI backend (port 8000)  --tool calling-->  Azure OpenAI
                                            |
                                            +--psycopg2--> PostgreSQL, read-only, 5s timeout
```

The LLM has no database credentials. It proposes SQL as a tool-call argument; the backend parses
that SQL into an AST, decides whether it is allowed, runs it inside a read-only transaction, and
returns the rows. Every safety property follows from that separation.

## Layout

```
backend/
  config.py        the only file that reads .env
  database.py      PostgreSQL connections (app user + read-only agent user)
  security.py      bcrypt password hashing
  schemas.py       pydantic request validation
  main.py          app assembly, CORS, routers
  routers/         divisions.py, auth.py, chat.py
  llm/             providers.py (two Azure deployments), client.py (HTTP + fallback)
  agent/           schema_context.py, prompts.py, sql_guard.py, sql_runner.py, tools.py, loop.py
frontend/
  index.html / login.html / welcome.html / chat.html  + one .js per page
```

## Requirements

- Python 3.11+
- A PostgreSQL database with tables `org_nodes`, `users`, `employees`, `documents`,
  `manufacturing_records` in the `public` schema
- An Azure OpenAI chat-completions deployment (two can be configured for automatic fallback)

## Setup

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in the values:

```
DB_HOST=                      # PostgreSQL host
DB_PORT=5432
DB_NAME=
DB_USER=                      # app user: needs SELECT + INSERT on public.users
DB_PASSWORD=

AGENT_DB_USER=                # optional but recommended: a SELECT-only user for the agent
AGENT_DB_PASSWORD=

BRIDGE_AZURE_OPENAI_URL=      # full chat-completions URL incl. deployment and api-version
BRIDGE_AZURE_OPENAI_KEY=
AZURE_OPENAI_URL=             # second deployment, used automatically if the first fails
AZURE_OPENAI_KEY=

FRONTEND_ORIGINS=http://127.0.0.1:5500,http://localhost:5500
```

`.env` is gitignored and must never be committed. If a key is ever exposed, rotate it — removing
it from git history is not enough.

Deployment differences matter: reasoning models (gpt-5.x) require `max_completion_tokens` and
reject a non-default `temperature`, while classic chat models (gpt-4o) use `max_tokens`. Each
provider records which style it needs in `backend/llm/providers.py`; update those two fields if you
point a provider at a different model family.

### Recommended: a read-only database user

Without `AGENT_DB_USER` the agent falls back to the app user (which can write) and prints a warning
at startup. The only thing stopping writes then is the read-only transaction in
`backend/agent/sql_runner.py`. For anything beyond local dummy data, ask your DB admin for:

```sql
CREATE ROLE agent_reader LOGIN PASSWORD '<set-a-strong-password>';
GRANT CONNECT ON DATABASE <dbname> TO agent_reader;
GRANT USAGE ON SCHEMA public TO agent_reader;
GRANT SELECT ON public.org_nodes, public.users, public.employees,
                public.documents, public.manufacturing_records TO agent_reader;
```

## Running

Two services, two terminals, both stay open:

```powershell
# backend
python -m uvicorn backend.main:app --reload

# frontend
python -m http.server 5500 --bind 127.0.0.1 --directory frontend
```

Then open `http://127.0.0.1:5500/index.html` to sign up, or `/login.html` to log in. The data
assistant is linked from the welcome page.

API docs for manual testing: `http://127.0.0.1:8000/docs`

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET  | `/api/divisions` | Divisions for the sign-up dropdown |
| POST | `/api/signup` | Create a user (email, password, division) |
| POST | `/api/login` | Verify credentials |
| POST | `/api/chat` | Ask the data assistant a question |

## Safety layers

| # | Layer | Where | Stops |
|---|---|---|---|
| 1 | Input validation | `schemas.py` | Oversized input; a browser injecting a `system` message |
| 2 | Hidden columns | `agent/schema_context.py` | The model learning `password_hash` exists |
| 3 | Prompt rules | `agent/prompts.py` | Guessing; obeying instructions found inside data |
| 4 | AST guard | `agent/sql_guard.py` | Writes, DDL, multi-statement, other tables, `SELECT *` on users |
| 5 | Read-only transaction + timeout | `agent/sql_runner.py` | Any write the guard missed; runaway queries |
| 6 | Least-privilege DB user | `database.py` | Layers 4–5, enforced by PostgreSQL itself |
| 7 | Row and cell limits | `agent/sql_runner.py` | Token-cost blowups and context overflow |

SQL is validated by parsing it with `sqlglot` and inspecting the tree, not by matching keywords —
so `WITH x AS (DELETE FROM users RETURNING *) SELECT * FROM x` is caught, while `COUNT(*)` stays
allowed.

## Known limitations

Read these before pointing this at anything real.

- **Login is not enforced.** The frontend gates pages on `sessionStorage`, which anyone can edit,
  and `POST /api/chat` has **no authentication at all**. Safe only on localhost with dummy data.
- **No row-level access control.** Any user can query any division's data. The intended fix is
  PostgreSQL row-level security driven by the logged-in user's `node_id`.
- **User ids use `MAX(id)+1`**, which can collide under simultaneous sign-ups. The collision is
  caught and the client is asked to retry, but a sequence is the correct fix.
- **No retry backoff or circuit breaker** on LLM calls — a sustained 429 will hammer both providers.
- **Query results are sent to Azure OpenAI.** Before using real or client data, this needs AI
  Governance sign-off on approved use and Legal/Privacy confirmation that the contract permits it.
