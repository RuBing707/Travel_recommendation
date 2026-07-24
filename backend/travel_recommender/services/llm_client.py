"""Minimal HTTP client for DeepSeek Chat Completions."""

from __future__ import annotations

import json
import os
from typing import Any, overload

import requests


DEEPSEEK_BASE_URL = os.environ.get(
    "DEEPSEEK_BASE_URL", "https://api.deepseek.com"
).rstrip("/")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash")
REQUEST_TIMEOUT_SECONDS = 60
MAX_ATTEMPTS = 2


class LLMClientError(RuntimeError):
    """Raised when a DeepSeek request cannot produce a usable response."""


@overload
def call_llm(
    system_prompt: str,
    user_message: str,
    response_format: dict[str, Any],
) -> dict[str, Any]: ...


@overload
def call_llm(
    system_prompt: str,
    user_message: str,
    response_format: None = None,
) -> str: ...


def call_llm(
    system_prompt: str,
    user_message: str,
    response_format: dict[str, Any] | None = None,
) -> dict[str, Any] | str:
    """Call DeepSeek and return either a JSON object or plain response text."""

    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise LLMClientError("请设置 DEEPSEEK_API_KEY 环境变量")

    payload: dict[str, Any] = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "stream": False,
        "temperature": 0.1,
        "max_tokens": 2048,
        "thinking": {"type": "disabled"},
    }
    if response_format is not None:
        # DeepSeek JSON mode accepts json_object; Pydantic enforces the full schema.
        payload["response_format"] = {"type": "json_object"}

    print("⏳ 正在调用 DeepSeek...")
    last_error: Exception | None = None
    for _attempt in range(MAX_ATTEMPTS):
        try:
            response = requests.post(
                f"{DEEPSEEK_BASE_URL}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            response_data = response.json()
            content = _extract_content(response_data)
            if response_format is not None:
                return _parse_json_object(content)
            return content.strip()
        except (requests.RequestException, TypeError, ValueError, KeyError) as exc:
            last_error = exc

    message = str(last_error) if last_error is not None else "未知错误"
    raise LLMClientError(f"DeepSeek API 调用失败（已重试一次）：{message}")


def _extract_content(response_data: Any) -> str:
    if not isinstance(response_data, dict):
        raise ValueError("DeepSeek 返回内容不是 JSON 对象")

    choices = response_data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("DeepSeek 返回内容缺少 choices")

    choice = choices[0]
    if not isinstance(choice, dict):
        raise ValueError("DeepSeek 返回的 choice 格式无效")
    if choice.get("finish_reason") == "length":
        raise ValueError("DeepSeek 输出因长度限制被截断")

    message = choice.get("message")
    if not isinstance(message, dict):
        raise ValueError("DeepSeek 返回内容缺少 message")
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("DeepSeek 返回了空内容")
    return content


def _parse_json_object(content: str) -> dict[str, Any]:
    normalized = content.strip()
    if normalized.startswith("```"):
        lines = normalized.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        normalized = "\n".join(lines).strip()

    parsed = json.loads(normalized)
    if not isinstance(parsed, dict):
        raise ValueError("DeepSeek JSON 输出必须是对象")
    return parsed
