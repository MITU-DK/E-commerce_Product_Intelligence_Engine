"""The Groq chat call, with other models to fall back on. Returns None when no credential is configured."""
import logging
import os

from config import GROQ_API_KEY, GROQ_MODEL

log = logging.getLogger(__name__)

# Each model has its own request quota, and providers retire models. Tried in order after GROQ_MODEL.
FALLBACKS = "openai/gpt-oss-20b,qwen/qwen3.8-27b"


def names():
    listed = [GROQ_MODEL, *os.getenv("GROQ_FALLBACK_MODELS", FALLBACKS).split(",")]
    return list(dict.fromkeys(name.strip() for name in listed if name.strip()))


def completion(client=None):
    import groq
    if client is None:
        if not GROQ_API_KEY:
            return None
        # No retries: a shopper should get another model or a plain search, not a wait.
        client = groq.Groq(api_key=GROQ_API_KEY, timeout=20, max_retries=0)

    def ask(model, messages, tools, tool_choice):
        # Reasoning models spend tokens thinking first. Low effort keeps tool choice quick.
        extra = {"reasoning_effort": "low"} if "gpt-oss" in model else {}
        response = client.chat.completions.create(
            model=model, messages=messages, tools=tools, tool_choice=tool_choice,
            temperature=0.2, max_tokens=900, extra_body=extra)
        message = response.choices[0].message
        calls = [{"id": c.id, "type": "function",
                  "function": {"name": c.function.name, "arguments": c.function.arguments}}
                 for c in message.tool_calls or []]
        return {"content": message.content, "tool_calls": calls, "model": model}

    def complete(messages, tools, tool_choice):
        *first, last = names()
        for model in first:
            try:
                return ask(model, messages, tools, tool_choice)
            except (groq.RateLimitError, groq.NotFoundError) as exc:
                log.warning("Model %s is unavailable (%s)", model, type(exc).__name__)
        return ask(last, messages, tools, tool_choice)

    return complete
