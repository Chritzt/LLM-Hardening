import json
import os
import re
from typing import Any, Dict, List

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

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


@app.get("/health")
async def health() -> Dict[str, str]:
    return {"status": "ok", "ollama": OLLAMA_BASE_URL}


@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_to_ollama(path: str, request: Request) -> JSONResponse:
    body_bytes = await request.body()
    payload: Dict[str, Any] = {}
    forward_body = body_bytes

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
                if payload.get("stream") is True:
                    payload["stream"] = False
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

    async with httpx.AsyncClient(timeout=120.0) as client:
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