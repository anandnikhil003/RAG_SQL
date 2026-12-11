"""
llm/providers.py  -  the list of LLM providers we can use, read from .env.

We have two Azure OpenAI deployments. The FIRST configured one is used normally.
If it fails (down, overloaded, misconfigured), client.py automatically tries the next one.

Different model families accept slightly different request fields:
  - gpt-4o (classic chat model):  "max_tokens", and any "temperature"
  - gpt-5.x (reasoning model):    "max_completion_tokens", and only the default temperature
Each provider records which style it needs, and client.py adapts every request to match.
"""

# "dataclass" auto-writes the boring parts of a small class (constructor, comparison...).
# "field" lets us tweak one attribute; here: hide the key when the object is printed.
from dataclasses import dataclass, field

from backend import config


@dataclass(frozen=True)                   # frozen=True -> values can't be changed after creation
class LLMProvider:
    name: str                             # a label for logs, e.g. "bridge"
    url: str                              # full chat-completions URL (deployment + api-version)
    api_key: str = field(repr=False)      # repr=False -> print(provider) never shows the key
    token_param: str = "max_tokens"       # name of the "max output length" field this model wants
    supports_temperature: bool = True     # False -> we must not send "temperature"


# Fallback order: first entry = primary. To swap primary and backup, swap the two entries.
# If you change a deployment in .env (e.g. gpt-4o -> gpt-5.1), update its two style fields here.
PROVIDER_SETTINGS = [
    {
        "name": "bridge",                 # deployment: gpt-5.1 (reasoning model)
        "url_setting": "BRIDGE_AZURE_OPENAI_URL",
        "key_setting": "BRIDGE_AZURE_OPENAI_KEY",
        "token_param": "max_completion_tokens",
        "supports_temperature": False,
    },
    {
        "name": "azure",                  # deployment: gpt-4o (classic chat model)
        "url_setting": "AZURE_OPENAI_URL",
        "key_setting": "AZURE_OPENAI_KEY",
        "token_param": "max_tokens",
        "supports_temperature": True,
    },
]


def get_providers() -> tuple[list[LLMProvider], list[str]]:
    """Return (providers that are fully configured, names of settings that are missing).

    Optional setting LLM_ONLY_PROVIDER (e.g. "azure") keeps just that one provider, which is
    useful to compare models in evals. Normally it is not set, so all providers are used.
    """
    providers: list[LLMProvider] = []
    missing: list[str] = []
    only = config.get("LLM_ONLY_PROVIDER")

    for entry in PROVIDER_SETTINGS:
        if only and entry["name"] != only:
            continue                      # skip every provider except the chosen one
        url = config.get(entry["url_setting"])
        key = config.get(entry["key_setting"])
        if url and key:
            providers.append(
                LLMProvider(
                    name=entry["name"],
                    url=url,
                    api_key=key,
                    token_param=entry["token_param"],
                    supports_temperature=entry["supports_temperature"],
                )
            )
        else:
            # Record which setting NAMES are missing (never values).
            if not url:
                missing.append(entry["url_setting"])
            if not key:
                missing.append(entry["key_setting"])

    return providers, missing
