"""
agent/loop.py  -  the agent loop: model -> tool -> model -> ... -> final answer.

One question, step by step:
  messages = [system prompt, (earlier chat turns), user question]
  repeat (at most MAX_STEPS times):
      send messages + tools to the LLM
      if the reply contains tool calls:
          run each one (tools.py) and append the results as "tool" messages
      else:
          the reply text is the final answer -> done
"""

# "field(default_factory=list)" gives each result its own fresh empty list.
from dataclasses import dataclass, field

from backend.agent.prompts import build_system_prompt
from backend.agent.tools import TOOLS, ToolOutcome, execute_tool_call
from backend.llm.client import chat_completion

# Safety brake: never more than this many model calls with tools for one question.
MAX_STEPS = 6

# Request settings. client.py adapts them per model (gpt-5.1 vs gpt-4o).
# max_tokens is generous because a reasoning model spends tokens thinking before it writes.
LLM_OPTIONS = {"max_tokens": 4000, "temperature": 0}


@dataclass
class AgentResult:
    answer: str
    steps: list[ToolOutcome] = field(default_factory=list)   # every query the agent tried
    providers: list[str] = field(default_factory=list)       # which provider answered each call
    total_tokens: int = 0

    def to_dict(self) -> dict:
        """JSON-friendly version for the API / frontend."""
        return {
            "answer": self.answer,
            "steps": [
                {
                    "sql": s.sql,
                    "ok": s.ok,
                    "error": s.error,
                    "columns": s.result.columns if s.result else [],
                    "rows": s.result.rows if s.result else [],
                    "truncated": s.result.truncated if s.result else False,
                }
                for s in self.steps
            ],
            "providers": self.providers,
            "total_tokens": self.total_tokens,
        }


def _count_tokens(reply: dict) -> int:
    """Tokens used by one call (input + output), if the provider reported them."""
    return (reply.get("usage") or {}).get("total_tokens") or 0


def answer_question(question: str, history: list[dict] | None = None) -> AgentResult:
    """Answer one question. `history` = earlier turns as [{"role": "user"/"assistant", "content": "..."}]."""

    # The conversation we send to the model. It grows as tools are called.
    messages = [{"role": "system", "content": build_system_prompt()}]
    messages += history or []
    messages.append({"role": "user", "content": question})

    result = AgentResult(answer="")

    for step_number in range(1, MAX_STEPS + 1):
        reply = chat_completion(messages, tools=TOOLS, tool_choice="auto", **LLM_OPTIONS)
        result.providers.append(reply["_provider"])
        result.total_tokens += _count_tokens(reply)

        message = reply["choices"][0]["message"]
        tool_calls = message.get("tool_calls") or []

        # ---- No tool calls: the model has written its final answer.
        if not tool_calls:
            result.answer = message.get("content") or "(The model returned an empty answer.)"
            return result

        # ---- Tool calls: first record the model's request in the conversation...
        # (We copy only the fields the API expects back, not everything Azure returned.)
        messages.append({
            "role": "assistant",
            "content": message.get("content"),
            "tool_calls": tool_calls,
        })

        # ...then run each call and append its result, linked by the same tool_call_id.
        for call in tool_calls:
            outcome = execute_tool_call(call)
            result.steps.append(outcome)
            status = "ok" if outcome.ok else f"failed: {outcome.error}"
            print(f"[agent] step {step_number} via {reply['_provider']}: {outcome.sql!r} -> {status}")
            messages.append({
                "role": "tool",
                "tool_call_id": call["id"],
                "content": outcome.text_for_llm,
            })

    # ---- Step limit reached: one last call WITHOUT tools, so the model must answer with what it has.
    messages.append({
        "role": "user",
        "content": "Step limit reached. Answer now using only the results above, "
                   "and say if the answer is incomplete.",
    })
    reply = chat_completion(messages, tools=TOOLS, tool_choice="none", **LLM_OPTIONS)
    result.providers.append(reply["_provider"])
    result.total_tokens += _count_tokens(reply)
    result.answer = reply["choices"][0]["message"].get("content") or "(No answer within the step limit.)"
    return result
