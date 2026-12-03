import hashlib
import json
import logging
import time
from datetime import datetime, timezone
import httpx
from pydantic import ValidationError
from ..errors import V2Error
from ..prompts import PROMPT_VERSION

logger = logging.getLogger("venture_v2.provider")


async def completion(
    base,
    key,
    model,
    messages,
    config,
    *,
    web=False,
    thinking=True,
    token_field="max_tokens",
    temperature=0.1,
    reasoning_effort=None,
):
    if not key or not base or not model:
        raise V2Error("provider_not_configured", "Chưa cấu hình đầy đủ nhà cung cấp AI cho Tư vấn khởi nghiệp.", 503)
    token_limit = getattr(config, "web_max_tokens", config.max_tokens) if web else config.max_tokens
    payload = {"model": model, "messages": messages, "stream": False, token_field: token_limit}
    if web:
        payload["tools"] = [{"type": "deepseek_web_search"}]
        if thinking:
            payload["thinking"] = {"type": "enabled"}
    else:
        payload["response_format"] = {"type": "json_object"}
        if temperature is not None:
            payload["temperature"] = temperature
        if reasoning_effort is not None:
            payload["reasoning_effort"] = reasoning_effort
    start = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(config.timeout - 5, connect=15)) as client:
            response = await client.post(base + "/chat/completions", headers={"Authorization": f"Bearer {key}"}, json=payload)
    except (httpx.ReadTimeout, httpx.ReadError, httpx.RemoteProtocolError, httpx.WriteError, httpx.WriteTimeout):
        # A paid call may already have finished remotely. Do not automatically repeat it.
        raise V2Error(
            "provider_outcome_unknown",
            "Kết nối gián đoạn sau khi gửi yêu cầu; cần chủ động thử lại để tránh tính phí lặp.",
            503) from None
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
        raise V2Error("provider_connection", "Chưa kết nối được provider.", 503, True) from None
    if response.status_code == 429:
        raise V2Error("provider_rate_limit", "Provider đang giới hạn lượt gọi.", 429, True)
    if response.is_error:
        err_meta = {}
        try:
            err_body = response.json().get("error")
            if isinstance(err_body, dict):
                err_meta = {k: err_body.get(k) for k in ("type", "code", "param") if err_body.get(k) is not None}
        except ValueError:
            pass
        logger.warning(
            "Provider HTTP error model=%s web=%s status=%s error=%s",
            model, web, response.status_code, err_meta,
        )
        raise V2Error(
            "provider_rejected",
            f"Provider từ chối yêu cầu (HTTP {response.status_code}); kiểm tra model, quyền hoặc cấu hình.",
            503)
    finish_reason = None
    try:
        data = response.json()
        if data.get("error"):
            logger.warning("Provider returned error object model=%s web=%s", model, web)
            raise ValueError("error_object")
        choice = data["choices"][0]
        finish_reason = choice.get("finish_reason")
        if finish_reason not in ("stop", "end_turn"):
            logger.warning(
                "Provider incomplete finish_reason=%s model=%s web=%s usage=%s",
                finish_reason, model, web, data.get("usage"),
            )
            raise ValueError("incomplete")
        message = choice["message"]
        content = message.get("content")
        if not isinstance(content, str) or not content.strip() or message.get("refusal"):
            logger.warning(
                "Provider empty or refused content model=%s web=%s finish_reason=%s refusal=%s usage=%s",
                model, web, finish_reason, bool(message.get("refusal")), data.get("usage"),
            )
            raise ValueError("empty")
    except (ValueError, KeyError, IndexError, TypeError):
        step = "nghiên cứu web" if web else "chuẩn hóa JSON"
        if finish_reason == "length":
            msg = f"Kết quả AI bị cắt ở bước {step} do vượt giới hạn độ dài đầu ra (finish_reason=length); chưa lưu thành báo cáo. Hãy thử lại."
        else:
            msg = f"Provider trả kết quả thiếu hoặc bị cắt ở bước {step} (finish_reason={finish_reason}); chưa lưu thành báo cáo."
        raise V2Error("provider_incomplete", msg, 503) from None
    # Preserve top-level citation/search metadata if the gateway places it outside choice.message.
    enriched_message = dict(message)
    for key in ("annotations", "server_tool_calls", "citations", "search_results", "web_search_results", "references"):
        if key not in enriched_message:
            if isinstance(choice.get(key), list):
                enriched_message[key] = choice[key]
            elif isinstance(data.get(key), list):
                enriched_message[key] = data[key]
    meta = {"requested_model": model, "returned_model": data.get("model"), "provider_request_id": data.get("id"),
            "usage": data.get("usage", {}), "duration_seconds": round(time.monotonic() - start, 3),
            "input_hash": hashlib.sha256(json.dumps(messages, ensure_ascii=False).encode()).hexdigest(),
            "schema_version": 2, "prompt_version": PROMPT_VERSION, "created_at": datetime.now(timezone.utc).isoformat()}
    # reasoning_content is deliberately neither returned nor persisted.
    return content, enriched_message, meta


def _strip_json_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return stripped


def _strip_schema_titles(node, *, in_properties=False):
    if isinstance(node, list):
        return [_strip_schema_titles(item) for item in node]
    if not isinstance(node, dict):
        return node
    cleaned = {}
    for key, value in node.items():
        if key == "title" and not in_properties:
            continue
        cleaned[key] = _strip_schema_titles(value, in_properties=(key == "properties"))
    return cleaned


async def structured(call, schema, system, context):
    compact_schema = _strip_schema_titles(schema.model_json_schema())
    messages = [
        {
            "role": "system",
            "content": (
                system
                + "\nChỉ trả JSON gọn đúng schema sau "
                + "(có thể bỏ qua trường tùy chọn đang rỗng [], null hoặc chuỗi rỗng): "
                + json.dumps(compact_schema, ensure_ascii=False, separators=(",", ":"))
            ),
        },
        {"role": "user", "content": json.dumps(context, ensure_ascii=False, separators=(",", ":"))},
    ]
    attempts = []
    for attempt in range(2):
        content, _, meta = await call(messages)
        attempts.append(meta)
        try:
            return schema.model_validate_json(_strip_json_fence(content)), {**meta, "schema_attempts": attempts}
        except ValidationError as exc:
            if attempt:
                raise V2Error(
                    "provider_schema",
                    "Kết quả AI không đúng cấu trúc sau một lần sửa.",
                    503) from None
            messages.extend([{"role": "assistant", "content": content}, {
                            "role": "user", "content": "Sửa JSON theo lỗi schema, không thêm sự thật: " + str(exc.errors(include_input=False))[:3000]}])
