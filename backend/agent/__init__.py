# Marks "agent" as a package. The SQL agent, one file per job:
#   schema_context.py -> WHAT the model may know about the database (tables, columns, meanings)
#   sql_guard.py      -> IS this SQL allowed? (checked before it ever reaches the database)
#   sql_runner.py     -> RUN allowed SQL safely (read-only, time limit, row limit)
#   tools.py, loop.py -> (Phase 2.2) the LLM side
