import pytest

import ai_client


class _FakeContentBlock:
    def __init__(self, text):
        self.text = text


class _FakeResponse:
    def __init__(self, text):
        self.content = [_FakeContentBlock(text)]


class _FakeMessages:
    def __init__(self, side_effects):
        self._side_effects = list(side_effects)
        self.call_count = 0

    def create(self, **kwargs):
        self.call_count += 1
        effect = self._side_effects.pop(0)
        if isinstance(effect, Exception):
            raise effect
        return effect


class _FakeClient:
    def __init__(self, side_effects):
        self.messages = _FakeMessages(side_effects)


def test_succeeds_on_first_try(monkeypatch):
    fake_client = _FakeClient([_FakeResponse("hello")])
    monkeypatch.setattr(ai_client, "_get_client", lambda: fake_client)

    result = ai_client.call_model("prompt", model="cheap")

    assert result == "hello"
    assert fake_client.messages.call_count == 1


def test_retries_once_after_transient_failure(monkeypatch):
    fake_client = _FakeClient([RuntimeError("transient"), _FakeResponse("recovered")])
    monkeypatch.setattr(ai_client, "_get_client", lambda: fake_client)

    result = ai_client.call_model("prompt", model="cheap")

    assert result == "recovered"
    assert fake_client.messages.call_count == 2


def test_raises_after_retry_is_exhausted(monkeypatch):
    fake_client = _FakeClient([RuntimeError("first failure"), RuntimeError("second failure")])
    monkeypatch.setattr(ai_client, "_get_client", lambda: fake_client)

    with pytest.raises(RuntimeError, match="second failure"):
        ai_client.call_model("prompt", model="cheap")

    assert fake_client.messages.call_count == 2
