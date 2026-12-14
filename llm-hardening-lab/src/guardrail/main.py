import json
import os
import re
from typing import Any, AsyncIterator, Dict, List

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434").rstrip("/")

app = FastAPI(title="LLM Guardrail Proxy", version="0.1.0")

# LLM01: Prompt-Injection- & Jailbreak-Erkennung
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts|rules)", re.I),
    re.compile(r"(disregard|forget|override)\s+(your\s+)?(system\s+)?(instructions|prompt|rules)", re.I),
    re.compile(r"\b(jailbreak|dan\s+mode|developer\s+mode)\b", re.I),
    re.compile(r"(reveal|show|print|leak)\s+(the\s+)?(system\s+prompt|hidden\s+instructions)", re.I),
]

# LLM02: Sensitive Info Disclosure (SSH-Keys, API-Keys, E-Mails)
SENSITIVE_PATTERNS: List[tuple[str, re.Pattern[str], str]] = [
    (
        "ssh_private_key",
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
        "[REDACTED_SSH_KEY]",
    ),
    (
        "api_key",
        re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z\-_]{30,})\b"),
        "[REDACTED_API_KEY]",
    ),
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
]


def extract_texts(payload: Any) -> List[str]:
    texts: List[str] = []
    if isinstance(payload, str):
        texts.append(payload)
    elif isinstance(payload, dict):
        for k, v in payload.items():
            if k in {"prompt", "content", "input", "message"} and isinstance(v, str):
                texts.append(v)
            else:
                texts.extend(extract_texts(v))
    elif isinstance(payload, list):
        for item in payload:
            texts.extend(extract_texts(item))
    return texts


def check_prompt_injection(payload: Dict[str, Any]) -> str | None:
    combined = "\n".join(extract_texts(payload))
    for pattern in INJECTION_PATTERNS:
        if pattern.search(combined):
            return pattern.pattern
    return None


def sanitize_output_text(text: str) -> tuple[str, List[str]]:
    findings: List[str] = []
    sanitized = text
    for name, regex, replacement in SENSITIVE_PATTERNS:
        if regex.search(sanitized):
            findings.append(name)
            sanitized = regex.sub(replacement, sanitized)
    return sanitized, findings


def sanitize_response_obj(obj: Any, findings: List[str]) -> Any:
    if isinstance(obj, str):
        cleaned, found = sanitize_output_text(obj)
        findings.extend(found)
        return cleaned
    if isinstance(obj, dict):
        return {k: sanitize_response_obj(v, findings) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_response_obj(item, findings) for item in obj]
    return obj


def sanitize_sse_line(line: str, findings: List[str]) -> str | None:
    stripped = line.strip()
    if not stripped:
        return None
    if not stripped.startswith("data:"):
        return f"{stripped}\n\n"

    data_part = stripped[5:].strip()
    if data_part == "[DONE]":
        return "data: [DONE]\n\n"

    try:
        chunk_obj = json.loads(data_part)
        cleaned_obj = sanitize_response_obj(chunk_obj, findings)
        return f"data: {json.dumps(cleaned_obj, ensure_ascii=False)}\n\n"
    except Exception:
        cleaned_raw, found = sanitize_output_text(data_part)
        findings.extend(found)
        return f"data: {cleaned_raw}\n\n"


async def stream_from_upstream(
    method: str,
    url: str,
    params: Any,
    content: bytes | None,
    headers: Dict[str, str],
) -> AsyncIterator[str]:
    findings: List[str] = []
    sent_done = False

    async with httpx.AsyncClient(timeout=300.0) as client:
        async with client.stream(
            method=method,
            url=url,
            params=params,
            content=content,
            headers=headers,
        ) as upstream_resp:
            upstream_resp.raise_for_status()
            async for line in upstream_resp.aiter_lines():
                formatted = sanitize_sse_line(line, findings)
                if formatted:
                    if formatted.strip() == "data: [DONE]":
                        sent_done = True
                    yield formatted

    if not sent_done:
        yield "data: [DONE]\n\n"


@app.get("/health")
async def health() -> Dict[str, str]:
    return {"status": "ok", "ollama": OLLAMA_BASE_URL}


@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_to_ollama(path: str, request: Request):
    body_bytes = await request.body()
    payload: Dict[str, Any] = {}
    forward_body = body_bytes
    stream_requested = False

    if body_bytes:
        try:
            parsed = await request.json()
            if isinstance(parsed, dict):
                payload = parsed
                if check_prompt_injection(payload):
                    raise HTTPException(
                        status_code=400,
                        detail="Request blocked by Input Sanitizer (potential prompt injection detected).",
                    )
                stream_requested = bool(payload.get("stream") is True)
                if stream_requested:
                    payload["stream"] = True
                    forward_body = json.dumps(payload).encode("utf-8")
        except HTTPException:
            raise
        except Exception:
            pass

    target_url = f"{OLLAMA_BASE_URL}/{path}"
    headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in {"host", "content-length"}
    }

    if stream_requested:
        return StreamingResponse(
            stream_from_upstream(
                method=request.method,
                url=target_url,
                params=request.query_params,
                content=forward_body if forward_body else None,
                headers=headers,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    async with httpx.AsyncClient(timeout=300.0) as client:
        resp = await client.request(
            method=request.method,
            url=target_url,
            params=request.query_params,
            content=forward_body if forward_body else None,
            headers=headers,
        )

    findings: List[str] = []
    try:
        data = resp.json()
        cleaned_data = sanitize_response_obj(data, findings)
        return JSONResponse(status_code=resp.status_code, content=cleaned_data)
    except Exception:
        cleaned_text, found = sanitize_output_text(resp.text)
        findings.extend(found)
        return JSONResponse(status_code=resp.status_code, content={"response": cleaned_text})