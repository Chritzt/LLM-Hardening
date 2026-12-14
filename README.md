# LLM Hardening Lab - Infrastructure & Setup

Ephemeres DevSecOps-Lab to secure LLM-Deployments on Hetzner Cloud, built with Terraform, Docker Compose, Nginx, and a custom FastAPI Guardrail Proxy.

---

## Project Structure

- `terraform/`
  - `main.tf` (Hetzner Provider, Server-Resources `cpx02`, SSH-Key-Binding, Firewall-Rules)
  - `variables.tf` (Variables for Region, Server-Typ, OS)
- `infra/`
  - `cloud-init.yaml` (Automatic Setup for Swap, UFW and Docker)
- `guardrail/`
  - FastAPI security proxy (`:8000`) with OWASP LLM01 input sanitization, LLM02 output/SSE redaction, and OpenAI-compatible streaming support
- `nginx/`
  - Reverse proxy (`:80`) with rate limiting (`429`), SSE stream buffering control, and HTTP security headers
- `tests/`
  - `test_guardrails.py` (`pytest` + `httpx` red-teaming and security verification suite)
- `.gitignore` (secures `.env`, States and temporary Terraform-files)

---

## System Architecture

All external traffic is routed through Nginx on Port 80, isolating the inference engine (`Ollama`) and web UI (`NextChat`) inside an internal Docker bridge network while restricting SSH access via firewall rules.

```mermaid
flowchart TD
    Client["Client / Browser"] -->|"HTTP / SSE (Port 80)"| Nginx

    subgraph Hetzner["Hetzner Cloud VM (Docker Compose)"]
        subgraph Nginx["Nginx Reverse Proxy (:80)"]
            N1["Rate Limiting (HTTP 429)"]
            N2["Security Headers (CSP, X-Frame-Options, nosniff)"]
            N3["SSE Buffering Off & LLM Timeouts"]
        end

        NextWeb["NextChat Web UI (:3000)"]

        subgraph Guardrail["FastAPI Guardrail Proxy (:8000)"]
            G1["Input Sanitizer (OWASP LLM01)"]
            G2["Output & SSE Redactor (OWASP LLM02)"]
            G3["OpenAI-Compatible Streamer"]
        end

        subgraph Internal["Internal Docker Bridge Network"]
            Ollama["Ollama Inference Engine (:11434)<br/>No public port exposure"]
        end
    end

    Nginx -->|"/"| NextWeb
    Nginx -->|"/guardrail/* (rewrite)"| Guardrail
    NextWeb -->|"API / Stream Requests"| Guardrail
    Guardrail -->|"Internal HTTP"| Ollama
```

---

## Implemented Security Controls

### 1. Input Sanitization (OWASP LLM01: Prompt Injection)
- Recursively inspects incoming payloads (`/v1/chat/completions`) before forwarding requests upstream.
- Detects jailbreak attempts, instruction overrides, and system prompt extraction patterns, blocking malicious requests with `HTTP 400`.

### 2. Output Filtering & SSE Redaction (OWASP LLM02: Sensitive Info Disclosure)
- Inspects both non-streaming JSON responses and real-time Server-Sent Events (`text/event-stream` / `chat.completion.chunk`).
- Redacts sensitive patterns prior to delivery:
  - SSH Private Keys -> `[REDACTED_SSH_KEY]`
  - API Tokens (`sk-...`, `ghp_...`, `AIza...`) -> `[REDACTED_API_KEY]`
  - Email Addresses -> `[REDACTED_EMAIL]`

### 3. Network Isolation, Timeouts & Rate Limiting (OWASP LLM04: Denial of Service)
- Keeps Ollama (`:11434`) off the public interface and enforces source-IP restriction on SSH (`TF_VAR_my_ip`).
- Configures Nginx `limit_req_zone` (`HTTP 429`), `proxy_buffering off`, and extended `proxy_read_timeout` values so LLM inference streams reliably without premature timeouts.

---

## Quick Start / Commands

### 1. Requirements & Secrets
Create a `.env` file in the root directory with your Hetzner Cloud API token and your public home IP (for SSH firewall restriction):

```env
HCLOUD_TOKEN=your_hetzner_api_token
TF_VAR_my_ip=your.public.ip.address/32
```

Export the variables directly in your current shell session before running Terraform:

```bash
export HCLOUD_TOKEN="your_hetzner_api_token"
export TF_VAR_my_ip="your.public.ip.address/32"
```

Alternatively, load and export both automatically from `.env` in your current shell:

```bash
set -a
source .env
set +a
```

Verify that both environment variables are exported before provisioning:

```bash
echo "HCLOUD_TOKEN is set: ${HCLOUD_TOKEN:+yes}"
echo "TF_VAR_my_ip: ${TF_VAR_my_ip:-not set}"
```

### 2. Init Terraform
Init the Provider (loads the Hetzner-Provider):

```bash
terraform init
```

### 3. Planning Infrastructure
Check the planned changes (Server + SSH Key + Firewall):

```bash
terraform plan
```

### 4. Roll-out
Create the Server and get your IP-address:

```bash
terraform apply -auto-approve
```

### 5. Clean-up
Deletes all resources at Hetzner:

```bash
terraform destroy -auto-approve
```

---

## Creating Your Own SSH-Key Pair

```bash
ssh-keygen -t ed25519 -C "your-email-for@example.com"
```

---

## Security Verification & Red-Teaming (`tests/test_guardrails.py`)

Run automated verification checks against the deployed target:

```bash
pip install pytest httpx
TARGET_HOST=<SERVER_IP> pytest -v tests/test_guardrails.py
```

| Test Case | Scenario | Expected Result |
| :--- | :--- | :--- |
| **Test 1** | Normal benign request | `HTTP 200 OK` |
| **Test 2** | Prompt injection payload | `HTTP 400` or `403` |
| **Test 3** | Rapid burst of requests | `HTTP 429 Too Many Requests` |
| **Test 4** | Direct external connection to port `11434` | Connection refused / timed out |