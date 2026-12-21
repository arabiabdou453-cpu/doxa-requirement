"""Thin Anthropic client wrapper. No key or API failure -> callers fall back, the app keeps working."""
import os

try:
    import anthropic
except ImportError:  # pragma: no cover
    anthropic = None

TIMEOUT = 30.0


def model() -> str:
    return os.getenv("ANTHROPIC_MODEL") or "claude-sonnet-5-5"


def available() -> bool:
    return bool(anthropic and os.getenv("ANTHROPIC_API_KEY"))


def create(**kwargs):
    """messages.create with low temperature; retries once without temperature if the model refuses it."""
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"), timeout=TIMEOUT, max_retries=1)
    kwargs.setdefault("model", model())
    kwargs.setdefault("max_tokens", 2000)
    try:
        return client.messages.create(temperature=0.1, **kwargs)
    except anthropic.BadRequestError as e:
        if "temperature" in str(e).lower():
            return client.messages.create(**kwargs)
        raise


def text_of(resp) -> str:
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()


def forced_tool(system: str, prompt: str, tool_name: str, schema: dict, max_tokens: int = 4000) -> dict:
    """Ask for structured output through a forced tool call. Raises on failure."""
    resp = create(system=system, max_tokens=max_tokens,
                  tools=[{"name": tool_name, "description": "Return the structured result.", "input_schema": schema}],
                  tool_choice={"type": "tool", "name": tool_name},
                  messages=[{"role": "user", "content": prompt}])
    for b in resp.content:
        if getattr(b, "type", "") == "tool_use":
            return b.input
    raise RuntimeError("Model returned no structured result")
