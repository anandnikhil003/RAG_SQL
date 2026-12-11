# Marks "llm" as a package. Everything about talking to the LLM providers lives here:
#   providers.py -> WHICH providers exist (URL + key from .env), in fallback order
#   client.py    -> HOW to send a chat request (with fallback to the next provider)
