# Workplan: Cloud AI Security & LLM Hardening Lab (Hetzner Cloud)

**Projekt-Ziel:** Automatisierte Bereitstellung einer gehärteten LLM-Infrastruktur in der Cloud nach dem OWASP Top 10 Standard für Large Language Models.

## Phase 1: Repository-Setup & Infrastructure as Code (Terraform & Hetzner)

**Das Ziel:** Ein sauberes GitHub-Repository anlegen, den Hetzner Cloud Account verbinden und eine gehärtete Instanz automatisiert via Terraform und Cloud-Init bereitstellen.

### AP 1.1: Repo-Init & Ordnerstruktur

- **Git Branch:** `feature/project-setup`
- **Aufgaben:**
  - [x] GitHub-Repository anlegen (`llm-hardening-lab`).
  - [x] Ordnerstruktur erstellen (`/terraform`, `/infra`, `/src/guardrail`, `/docker/nginx`, `/docs`, `/tests`).
  - [x] `.gitignore` anlegen (mit Einträgen für `.terraform/`, `*.tfstate`, `.env`, `*.pem`, `__pycache__/`).
  - [x] `README.md` mit Projektbeschreibung, Quickstart und Architektur-Diagramm anlegen.
- **Ziel:** Basis-Commit im `main`-Branch verfügbar.

### AP 1.2: Cloud Infrastructure & Server Provisioning

- **Git Branch:** `feature/infra-setup`
- **Aufgaben:**
  - [x] Hetzner API-Token (Read/Write) in der Cloud Console unter *Security -> API Tokens* erstellen.
  - [x] SSH-Schlüsselpaar lokal generieren (`ssh-keygen -t ed25519 -C "llm-lab"`) und über `terraform/ssh.tf` bei Hetzner hinterlegen.
  - [x] `/terraform/main.tf` & `/terraform/variables.tf` schreiben: Provider-Config (`hetznercloud/hcloud`), `cpx02` Instanz (Ubuntu 24.04 LTS), Standort `hel1` (Helsinki).
  - [x] **Hetzner Firewall Rule definieren:**
    - Inbound SSH (Port 22): Nur eigene IP (`var.my_ip`) erlauben.
    - Inbound Web (Port 80 / 443): Öffentlich (`0.0.0.0/0`, `::/0`).
    - Inbound Ollama API (Port 11434): **Gesperrt** (Kein externer Zugriff).
  - [x] `terraform apply` ausführen und SSH-Verbindung zur Cloud-Instanz verifizieren (`ssh root@<SERVER_IP>`).
- **Ziel:** Eine laufende, netzwerktechnisch abgeschottete Cloud-Instanz bei Hetzner.

## Phase 2: System-Bootstrapping & LLM Runtime Engine

**Das Ziel:** Die Instanz automatisiert via `cloud-init.yaml` mit UFW, Swap-Speicher und Docker vorbereiten und ein leichtes Modell laden.

### AP 2.1: Swap-Speicher & OS Hardening

- **Git Branch:** `feature/infra-setup` (Fortsetzung)
- **Aufgaben:**
  - [x] Host-Firewall (`ufw`) konfigurieren (Default Deny Incoming, Allow `22/tcp` & `80/tcp`).
  - [x] **2 GB Swap-Speicher automatisiert über `cloud-init.yaml` einrichten:**

    ```bash
    fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
    grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
    ```

  - [x] Docker & Docker Compose Plugin automatisiert installieren und Dateien nach `/docker` ausrollen.
- **Ziel:** Reproduzierbares OS-Bootstrapping mit stabiler RAM-Erweiterung auf der Instanz.

### AP 2.2: Ollama Container Deployment

- **Git Branch:** `feature/infra-setup` (Fortsetzung)
- **Aufgaben:**
  - [x] Ollama im internen Docker-Netzwerk (`llm-net`) ohne externes Port-Mapping (`11434`) starten.
  - [x] Leichtgewichtige Modell-Runtime ziehen (`tinyllama` mit 1.1B Parametern):

    ```bash
    docker exec ollama ollama pull tinyllama
    ```

  - [x] Lokale OpenAI-kompatible API-Antwort über das interne Netzwerk verifizieren.
- **Ziel:** Ein funktionierendes, isoliertes LLM auf der Cloud-Instanz.

## Phase 3: AI Security Gateway & Nginx Hardening

**Das Ziel:** Einen Python-Proxy (Guardrail) und einen Nginx Reverse Proxy davor schalten, um Prompt Injections, Data Leaks und DoS abzufangen.

### AP 3.1: Custom Guardrail Proxy (OWASP Top 10 for LLMs)

- **Git Branch:** `feature/guardrail-proxy`
- **Aufgaben:**
  - [x] FastAPI-Projekt im Ordner `/src/guardrail` aufsetzen (`main.py`, `Dockerfile`, `requirements.txt`).
  - [x] **Input Sanitizer (Schutz vor LLM01: Prompt Injection):** Modul schreiben, das System-Prompt-Overrides (z. B. `"ignore previous instructions"`, `"jailbreak"`) analysiert und mit `HTTP 400` blockiert.
  - [x] **Output Sanitizer (Schutz vor LLM02: Sensitive Info Disclosure):** Modul schreiben, das sowohl JSON-Antworten als auch Echtzeit-SSE-Streams (`text/event-stream`) mit Regex auf versehentlich geleakte API-Keys, SSH-Private-Keys oder E-Mails prüft und redigiert.
  - [x] OpenAI-kompatibles SSE-Streaming (`chat.completion.chunk` + `data: [DONE]`) und Request-Forwarding an Ollama (`http://ollama:11434`) umsetzen.
- **Ziel:** Ein funktionierender Security-Middleware-Container mit voller Streaming-Unterstützung.

### AP 3.2: Nginx Reverse Proxy & Rate-Limiting

- **Git Branch:** `feature/nginx-hardening`
- **Aufgaben:**
  - [x] `/docker/nginx/nginx.conf` erstellen:
    - **Rate Limiting:** `limit_req_zone` pro Client-IP (Schutz vor DoS / LLM04: Model Denial of Service mit `HTTP 429`).
    - **Security Headers:** `X-Frame-Options DENY`, `X-Content-Type-Options nosniff`, `Content-Security-Policy`.
    - **Streaming & Routing:** Reverse Proxy auf `NextChat` (`/`) und `FastAPI Guardrail` (`/guardrail/*`) mit `proxy_buffering off` für SSE-Streams.
  - [x] `/docker/docker-compose.yml` schreiben, die Nginx, NextChat, den Python-Guardrail-Proxy und Ollama im gemeinsamen internen Docker-Netzwerk orchestriert.
  - [x] Stack starten: `docker compose up -d --build`.
- **Ziel:** Der komplette gehärtete AI-Stack läuft hinter einem Reverse Proxy.

## Phase 4: Verification, Threat Modeling & Interview Showcase

**Das Ziel:** Das Projekt mit automatisierten Security-Tests prüfen und die Dokumentation für Bewerbungen finalisieren.

### AP 4.1: Red-Teaming & Security Verification

- **Git Branch:** `feature/verification`
- **Aufgaben:**
  - [x] Test-Skript (`/tests/test_guardrails.py`) mit `pytest` und `httpx` schreiben:
    - Test 1: Normale Anfrage $\rightarrow$ Status `200` (Success).
    - Test 2: Prompt-Injection-Payload $\rightarrow$ Status `400` / `403` (Blocked by Guardrail).
    - Test 3: DoS Rate-Limit Test (schnelle Folgeanfragen) $\rightarrow$ Status `429` (Too Many Requests).
    - Test 4: Direkter Zugriff auf Port `11434` von außen $\rightarrow$ Connection Refused / Timeout.
- **Ziel:** Nachweisbarer Schutz durch verifizierte Testfälle.

### AP 4.2: Documentation & Portfolio Finalization

- **Git Branch:** `main`
- **Aufgaben:**
  - [x] Mermaid.js Architekturskizze in die `README.md` einbinden.
  - [x] OWASP Top 10 LLM Countermeasures & Setup-Anleitung dokumentieren.
  - [x] Repository auf Secrets prüfen und für Portfolio-Zwecke veröffentlichen.
- **Ziel:** Ein einsatzbereites, hochprofessionelles GitHub-Repository für Bewerbungen.