# LLM Hardening Lab - Infrastructure & Setup

Ephemeres DevSecOps-Lab to secure LLM-Deployments on Hetzner Cloud, build with terraform.

## Project Structure
- `terraform/`
  - `main.tf` (Hetzner Provider, Server-Resources `cpx02`, SSH-Key-Binding, Firewall-Rules)
  - `variables.tf` (Variables for Region, Server-Typ, OS)
- `infra/`
  - `cloud-init.yaml` (Automatic Setup for Swap, UFW and Docker)
- `.gitignore` (secures `.env`, States and temporary Terraform-files)


## Quick Start / Commands

### 1. Requirements & Secrets
Create a `.env`-Datei in the Root-Directory with your Hetzner Cloud API-Token:
```env
HCLOUD_TOKEN=your_token
TF_VAR_my_ip=your_ip
```
### 2. Init Terraform

Init the Provider (loads the Hetzner-Provider)

```bash
    set -a; source .env; set +a; terraform init
```

### 3. Planing infrastructure

Check the planed Changes (Server + SSH Key): 

```bash 
    set -a; source .env; set +a; terraform plan
```

### 4. Roll-out

Create the Server and get your IP-address: 

```bash 
    set -a; source .env; set +a; terraform apply -auto-approve
```

### 5. Clean-up

Deletes all ressources at Hetzner

```bash 
    set -a; source .env; set +a; terraform destroy -auto-approve
```

---

## Creating your own SSH-Key paar

```bash 
    ssh-keygen -t ed25519 -C "your-email-for@example.com"
```
