import json
from typing import Any

import pytest
import requests

from travel_recommender.services import llm_client


class _FakeResponse:
    def __init__(self, content: str, finish_reason: str = "stop") -> None:
        self._data = {
            "choices": [
                {
                    "finish_reason": finish_reason,
                    "message": {"content": content},
                }
            ]
        }

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self._data


def test_call_llm_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    with pytest.raises(llm_client.LLMClientError, match="请设置 DEEPSEEK_API_KEY"):
        llm_client.call_llm("system", "user")


def test_call_llm_posts_json_mode_and_parses_object(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    captured: dict[str, Any] = {}

    def fake_post(url: str, **kwargs: Any) -> _FakeResponse:
        captured["url"] = url
        captured.update(kwargs)
        return _FakeResponse(json.dumps({"travel_date": "周六"}, ensure_ascii=False))

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(llm_client.requests, "post", fake_post)

    result = llm_client.call_llm("输出 JSON", "用户消息", {"type": "object"})

    assert result == {"travel_date": "周六"}
    assert captured["url"].endswith("/chat/completions")
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["json"]["response_format"] == {"type": "json_object"}
    assert captured["json"]["model"] == llm_client.DEEPSEEK_MODEL
    assert "正在调用 DeepSeek" in capsys.readouterr().out


def test_call_llm_returns_plain_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(
        llm_client.requests,
        "post",
        lambda *_args, **_kwargs: _FakeResponse("  推荐回复  "),
    )

    assert llm_client.call_llm("system", "user") == "推荐回复"


def test_call_llm_retries_once_after_request_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def fake_post(*_args: Any, **_kwargs: Any) -> _FakeResponse:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise requests.Timeout("temporary timeout")
        return _FakeResponse("重试成功")

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(llm_client.requests, "post", fake_post)

    assert llm_client.call_llm("system", "user") == "重试成功"
    assert calls == 2


def test_call_llm_raises_after_two_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def fake_post(*_args: Any, **_kwargs: Any) -> _FakeResponse:
        nonlocal calls
        calls += 1
        raise requests.Timeout("still unavailable")

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(llm_client.requests, "post", fake_post)

    with pytest.raises(llm_client.LLMClientError, match="已重试一次"):
        llm_client.call_llm("system", "user")

    assert calls == 2
