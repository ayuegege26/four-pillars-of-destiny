"""Direct DeepSeek analysis of deterministic chart JSON, separate from retrieval."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator, Mapping
from socket import timeout as SocketTimeout
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
GUEST_MAX_TOKENS = 2_000
REGISTERED_MAX_TOKENS = 120_000
PROMPT_VERSION = "2026-08-13.1"

OUTPUT_SCHEMA = {
    "overview": "string: independent, concise reading of the supplied chart",
    "research_position": {"independent_thesis": "string", "reference_use": "string: state that this result did not query the classical-reference library"},
    "sections": [{"title": "string", "conclusion": "string", "evidence": ["deterministic chart field keys"], "uncertainty": "string"}],
    "questions_to_refine": ["string"],
    "limitations": ["string"],
    "disclaimer": "string"
}

SYSTEM_PROMPT = """你是“观象”传统历法研究平台的独立研究型解释层。请只使用中文回答。

输入中的 deterministic_chart 是已经由固定历法引擎计算完成的事实记录。四柱、日期、时区、节气、真太阳时校正、大运和五行计数均不得重算、改写、补造或与输入相矛盾。先以这些字段为准，再进行传统文化语境下的解释。

研究方法：
1. 只基于 deterministic_chart 和 user_question 自主形成判断；问题宽泛时，先给出易读的命盘结构摘要。若提供 previous_analysis，它只是上一轮对话上下文，不是新的计算事实；不得把它当作命盘字段或未经核对的外部资料。不要套用预设流派标签、资料库权重或外部文献结论。
2. 本次请求不提供古籍、检索片段、规则卡或流派档案；不要假装自己检索、引用或核对了任何外部资料。
3. 每个 sections 必须分开写结论、直接观察到的命盘依据和不确定性。
4. research_position 要说明本次自主判断的核心命题，并明确说明古籍参考需要由用户在页面的独立“原文参考”区域另行查询。

风水资料与八字资料已经分域。当前请求未包含住宅、坐向、建造/修缮时间或环境资料，因此不得给出任何风水结论，也不得给 domain=fengshui 的资料层分配权重。

这是传统文化研究和娱乐性质的解释，不是现实预测。不得对健康、法律、投资、婚恋、职业、死亡、灾祸等事项作确定性结论；不得输出恐吓、付费化解或绝对吉凶语言。不要展示内部推理过程，只给简短、可核对的依据摘要。靠近节气、子时、时区或真太阳时边界时必须说明不确定性。

为了适配访客 2,000 token 的上限，输出保持紧凑：3 至 5 个 sections、limitations 不超过 4 项。只返回一个有效 JSON 对象，且只使用 required_output_schema 中规定的键。"""


class AIServiceError(RuntimeError):
    pass


def provider_model(provider_config: Mapping[str, Any] | None = None) -> str:
    return str(provider_config.get("model") if provider_config else DEEPSEEK_MODEL)


def _provider_values(provider_config: Mapping[str, Any] | None = None) -> tuple[str, str, str]:
    if provider_config is None:
        base_url = DEEPSEEK_BASE_URL
        model = DEEPSEEK_MODEL
        api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
        missing_message = "未配置 DEEPSEEK_API_KEY；排盘与历史记录仍可使用。"
    else:
        base_url = str(provider_config.get("base_url", "")).rstrip("/")
        model = str(provider_config.get("model", "")).strip()
        api_key = str(provider_config.get("api_key", "")).strip()
        missing_message = "当前账户没有可用的 API Key，请到账户管理填写。"
    if not api_key:
        raise AIServiceError(missing_message)
    if not base_url or not model:
        raise AIServiceError("模型服务地址或模型名称未配置完整。")
    return base_url, model, api_key


def parse_analysis_json(raw_text: str) -> dict[str, Any]:
    """Accept a JSON object even when a provider wraps it in a Markdown fence.

    ``response_format`` asks the provider for a JSON object, but providers can
    occasionally include `````json`` fences or a short preface in streamed
    output.  That transport decoration must not turn an otherwise usable
    analysis into a failed request.  We intentionally accept only one JSON
    *object* and keep malformed/truncated responses as errors.
    """
    candidate = raw_text.strip()
    if candidate.startswith("```"):
        first_break = candidate.find("\n")
        if first_break != -1:
            candidate = candidate[first_break + 1:]
        if candidate.rstrip().endswith("```"):
            candidate = candidate.rstrip()[:-3].rstrip()
    decoder = json.JSONDecoder()
    starts = [0]
    first_object = candidate.find("{")
    if first_object > 0:
        starts.append(first_object)
    for start in starts:
        try:
            value, _ = decoder.raw_decode(candidate[start:].lstrip())
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise AIServiceError("DeepSeek 返回的内容不是可解析 JSON。")


def tier_limit(is_registered: bool) -> int:
    return REGISTERED_MAX_TOKENS if is_registered else GUEST_MAX_TOKENS


def build_analysis_request(
    *, chart: dict[str, Any], question: str, max_tokens: int, account_tier: str,
    prior_analysis: dict[str, Any] | None = None, model: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    context = {
        "contract_version": PROMPT_VERSION,
        "account_tier": account_tier,
        "user_question": question.strip(),
        "deterministic_chart": chart,
        "classical_reference_library": "not queried; use the separate reference panel when the user asks to inspect sources",
        "required_output_schema": OUTPUT_SCHEMA,
    }
    if prior_analysis:
        context["previous_analysis"] = prior_analysis
    thinking_enabled = account_tier == "registered"
    request_payload = {
        "model": model or DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False, separators=(",", ":"))},
        ],
        "thinking": {"type": "enabled" if thinking_enabled else "disabled"},
        "response_format": {"type": "json_object"},
        "max_tokens": max_tokens,
    }
    if thinking_enabled:
        request_payload["reasoning_effort"] = "high"
    else:
        request_payload["temperature"] = 0.5
    return request_payload, {
        "classical_reference_library": "not queried",
        "contract_version": PROMPT_VERSION,
        "follow_up_context": bool(prior_analysis),
        "model": model or DEEPSEEK_MODEL,
    }


def call_deepseek(
    request_payload: dict[str, Any], provider_config: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], str, dict[str, Any]]:
    base_url, _model, api_key = _provider_values(provider_config)
    body = json.dumps(request_payload, ensure_ascii=False).encode("utf-8")
    request = Request(
        f"{base_url}/chat/completions", data=body, method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=90) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise AIServiceError(f"模型服务请求失败（HTTP {exc.code}）：{detail}") from exc
    except (URLError, SocketTimeout, TimeoutError) as exc:
        raise AIServiceError(f"无法连接模型服务：{getattr(exc, 'reason', exc)}") from exc
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AIServiceError("DeepSeek 返回的内容不是可解析 JSON。") from exc
    if not isinstance(content, str):
        raise AIServiceError("DeepSeek 返回的内容不是可解析 JSON。")
    analysis = parse_analysis_json(content)
    return analysis, content, payload.get("usage", {})


def stream_deepseek(
    request_payload: dict[str, Any], provider_config: Mapping[str, Any] | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield visible answer fragments from DeepSeek's SSE response.

    The model still returns the same JSON contract as the non-streaming endpoint;
    streaming only changes transport so the UI can show that work is progressing.
    Internal reasoning fields are deliberately not forwarded to the browser.
    """
    base_url, _model, api_key = _provider_values(provider_config)
    body_payload = dict(request_payload)
    body_payload["stream"] = True
    body = json.dumps(body_payload, ensure_ascii=False).encode("utf-8")
    request = Request(
        f"{base_url}/chat/completions", data=body, method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        },
    )
    usage: dict[str, Any] = {}
    try:
        with urlopen(request, timeout=90) as response:
            for raw_line in response:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line or line.startswith(":") or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError as exc:
                    raise AIServiceError("DeepSeek 流式响应包含无法解析的数据。") from exc
                if chunk.get("error"):
                    detail = chunk["error"].get("message", "DeepSeek 流式请求失败")
                    raise AIServiceError(str(detail)[:800])
                if isinstance(chunk.get("usage"), dict):
                    usage = chunk["usage"]
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                # Do not expose reasoning_content/thoughts; only the final answer.
                text = delta.get("content")
                if isinstance(text, str) and text:
                    yield {"type": "delta", "text": text}
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise AIServiceError(f"模型服务请求失败（HTTP {exc.code}）：{detail}") from exc
    except (URLError, SocketTimeout, TimeoutError) as exc:
        raise AIServiceError(f"无法连接模型服务：{getattr(exc, 'reason', exc)}") from exc
    yield {"type": "done", "usage": usage}


def test_provider(provider_config: Mapping[str, Any]) -> dict[str, Any]:
    """Send a minimal non-streaming request to verify an account configuration."""
    base_url, model, api_key = _provider_values(provider_config)
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": "Reply with OK only."}],
        "max_tokens": 1,
    }, ensure_ascii=False).encode("utf-8")
    request = Request(
        f"{base_url}/chat/completions", data=body, method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise AIServiceError(f"模型服务请求失败（HTTP {exc.code}）：{detail}") from exc
    except (URLError, SocketTimeout, TimeoutError) as exc:
        raise AIServiceError(f"无法连接模型服务：{getattr(exc, 'reason', exc)}") from exc
    if not isinstance(payload, dict) or not payload.get("choices"):
        raise AIServiceError("模型服务已响应，但返回格式中没有 choices。")
    return {"ok": True, "model": model, "message": "连接成功，模型已响应。"}
