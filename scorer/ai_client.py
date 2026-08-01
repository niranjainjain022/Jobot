import anthropic

_client = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def call_model(prompt: str, model: str, max_tokens: int = 1024) -> str:
    client = _get_client()

    last_error: Exception = RuntimeError("call_model failed with no attempts made")
    for attempt in range(2):
        try:
            response = client.messages.create(
                model=model,
                max_tokens=max_tokens,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.content[0].text
        except Exception as exc:
            last_error = exc

    raise last_error
