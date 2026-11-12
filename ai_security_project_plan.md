# Workplan: Cloud AI Security & LLM Hardening Lab (Hetzner Cloud)

**Projekt-Ziel:** Automatisierte Bereitstellung einer gehärteten LLM-Infrastruktur in der Cloud nach dem OWASP Top 10 Standard für Large Language Models.

## Phase 1: Repository-Setup & Infrastructure as Code (Terraform & Hetzner)

**Das Ziel:** Ein sauberes GitHub-Repository anlegen, den Hetzner Cloud Account verbinden und eine gehärtete CPX11-Instanz automatisiert via Terraform bereitstellen.

### AP 1.1: Repo-Init & Ordnerstruktur

* **Git Branch:** `feature/project-setup`

* **Aufgaben:**

  * [ ] GitHub-Repository anlegen (`aws-llm-hardening-lab`).

  * [ ] Ordnerstruktur erstellen (`/terraform`, `/src/guardrail`, `/docker/nginx`, `/docs`, `/tests`).

  * [ ] `.gitignore` anlegen (mit Einträgen für `.terraform/`, `*.tfstate`, `.env`, `*.pem`, `__pycache__/`).

  * [ ] `README.md` mit erster Projektbeschreibung und Threat-Model-Skizze anlegen.

* **Ziel:** Basis-Commit im `main`-Branch verfügbar.

### AP 1.2: Cloud Infrastructure & Server Provisioning

* **Git Branch:** `feature/infra-setup`

* **Aufgaben:**

  * [ ] Hetzner API-Token (Read/Write) in der Cloud Console unter *Access -> API Tokens* erstellen.

  * [ ] SSH-Schlüsselpaar lokal generieren (`ssh-keygen -t ed25519 -C "llm-lab"`) und den Public Key bei Hetzner hinterlegen.

  * [ ] `/terraform/main.tf` schreiben: Provider-Config (`hetznercloud/hcloud`), `cpx11` Instanz (Ubuntu 24.04 LTS), Standort `nbg1` (Nürnberg) oder `fsn1` (Falkenstein).

  * [ ] **Hetzner Firewall Rule definieren:**

    * Inbound SSH (Port 22): Nur eigene IP erlauben.

    * Inbound Web (Port 80 / 443): Öffentlich (`0.0.0.0/0`).

    * Inbound Ollama API (Port 11434): **Gesperrt** (Kein externer Zugriff).

  * [ ] `terraform apply` ausführen und SSH-Verbindung zur Cloud-Instanz verifizieren (`ssh root@<SERVER_IP>`).

* **Ziel:** Eine laufende, netzwerktechnisch abgeschottete Cloud-Instanz bei Hetzner.

## Phase 2: System-Bootstrapping & LLM Runtime Engine

**Das Ziel:** Die Instanz mit Swap-Speicher für stabile Ausführung vorbereiten, Docker orchestrieren und ein leichtes Modell laden.

### AP 2.1: Swap-Speicher & OS Hardening

* **Git Branch:** `feature/infra-setup` (Fortsetzung)

* **Aufgaben:**

  * [ ] Per SSH auf die Hetzner-Instanz verbinden.

  * [ ] **4 GB Swap-Speicher konfigurieren:**

    ```bash
    sudo fallocate -l 4G /swapfile
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
    sudo swapon /swapfile
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
    ```

  * [ ] Docker & Docker Compose Plugin auf dem Server installieren:

    ```bash
    sudo apt update && sudo apt install -y docker.io docker-compose-v2
    sudo usermod -aG docker $USER
    ```

* **Ziel:** Stabile RAM-Erweiterung auf der Instanz, damit das Modell nicht wegen Out-Of-Memory (OOM) abstürzt.

### AP 2.2: Ollama Container Deployment

* **Git Branch:** `feature/infra-setup` (Fortsetzung)

* **Aufgaben:**

  * [ ] Ollama via Docker starten (gebunden an `127.0.0.1:11434`, um direktes Exposing zu verhindern):

    ```bash
    docker run -d -v ollama:/root/.ollama -p 127.0.0.1:11434:11434 --name ollama ollama/ollama
    ```

  * [ ] Leichtgewichtige Modell-Runtime ziehen (`tinyllama` mit 1.1B Parametern):

    ```bash
    docker exec -it ollama ollama pull tinyllama
    ```

  * [ ] Lokale API-Antwort via `curl http://127.0.0.1:11434/api/generate` auf der Instanz verifizieren.

* **Ziel:** Ein funktionierendes, isoliertes LLM auf der Cloud-Instanz.

## Phase 3: AI Security Gateway & Nginx Hardening

**Das Ziel:** Ein Python-Proxy (Guardrail) und einen Nginx Reverse Proxy davor schalten, um Prompt Injections, Data Leaks und DoS abzufangen.

### AP 3.1: Custom Guardrail Proxy (OWASP Top 10 for LLMs)

* **Git Branch:** `feature/guardrail-proxy`

* **Aufgaben:**

  * [ ] FastAPI-Projekt im Ordner `/src/guardrail` aufsetzen (`main.py`, `Dockerfile`, `requirements.txt`).

  * [ ] **Input Sanitizer (Schutz vor LLM01: Prompt Injection):** Modul schreiben, das System-Prompt-Overrides (z.B. `"ignore previous instructions"`, `"jailbreak"`) analysiert und blockiert.

  * [ ] **Output Sanitizer (Schutz vor LLM02: Sensitive Info Disclosure):** Modul schreiben, das die Antwort mit Regex auf versehentlich gelakte API-Keys, SSH-Keys oder E-Mails prüft.

  * [ ] Request Forwarding an das lokale Ollama-Modell umsetzen (`http://ollama:11434`).

* **Ziel:** Ein funktionierender Security-Middleware-Container.

### AP 3.2: Nginx Reverse Proxy & Rate-Limiting

* **Git Branch:** `feature/nginx-hardening`

* **Aufgaben:**

  * [ ] `/docker/nginx/nginx.conf` erstellen:

    * **Rate Limiting:** Max. 5 Requests/Min pro IP (Schutz vor DoS / LLM04: Model Denial of Service).

    * **Security Headers:** `X-Frame-Options DENY`, `X-Content-Type-Options nosniff`, strict CSP Policy.

  * [ ] `/docker/docker-compose.yml` schreiben, die Nginx, den Python-Guardrail-Proxy und Ollama in einem gemeinsamen Docker-Netzwerk orchestriert.

  * [ ] Stack starten: `docker compose up -d`.

* **Ziel:** Der komplette gehärtete AI-Stack läuft hinter einem Reverse Proxy.

## Phase 4: Verification, Threat Modeling & Interview Showcase

**Das Ziel:** Das Projekt mit automatisierten Security-Tests prüfen und die Dokumentation für Vorstellungsgespräche finalisieren.

### AP 4.1: Red-Teaming & Security Verification

* **Git Branch:** `feature/verification`

* **Aufgaben:**

  * [ ] Test-Skript (`/tests/test_guardrails.py`) schreiben:

    * Test 1: Normale Anfrage $\rightarrow$ Status 200 (Success).

    * Test 2: Prompt-Injection-Payload $\rightarrow$ Status 400/403 (Blocked by Guardrail).

    * Test 3: DoS Rate-Limit Test (6 Anfragen schnell hintereinander) $\rightarrow$ Status 429 (Too Many Requests).

    * Test 4: Direkter Zugriff auf Port 11434 von außen $\rightarrow$ Connection Refused.

* **Ziel:** Nachweisbarer Schutz durch verifizierte Testfälle.

### AP 4.2: Documentation & Portfolio Finalization

* **Git Branch:** `main`

* **Aufgaben:**

  * [ ] Mermaid.js Architekturskizze in die `README.md` einbinden.

  * [ ] Mapping-Tabelle veröffentlichen (OWASP Top 10 LLM Risks vs. implementierte Countermeasures).

  * [ ] 1-Command-Deployment-Skript (`deploy.sh`) für Vorführungen in Interviews hinterlegen.

* **Ziel:** Ein einsatzbereites, hochprofessionelles GitHub-Repository für Bewerbungen.