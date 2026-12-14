terraform {
  required_version = ">= 1.0.0"
  required_providers {
    hcloud = {
      source  = "hetznercloud/hcloud"
      version = "~> 1.45"
    }
  }
}

resource "hcloud_firewall" "mywall" {
  name = "my-wall"

  # 1. Inbound SSH (Port 22): Only own IP
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "22"
    source_ips = [
      var.my_ip
    ]
  }

  # 2. Inbound Web (Port 80 / 443): Public to all
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "80"
    source_ips = [
      "0.0.0.0/0",
      "::/0"
    ]
  }

  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "443"
    source_ips = [
      "0.0.0.0/0",
      "::/0"
    ]
  }
}

resource "hcloud_server" "node" {
  name         = "llm-hardening-node"
  server_type  = var.server_type
  image        = var.os_type
  location     = var.location
  ssh_keys     = [hcloud_ssh_key.default.id]
  firewall_ids = [hcloud_firewall.mywall.id]

  user_data = templatefile("${path.module}/../infra/cloud-init.yaml", {
      nginx_conf_b64         = filebase64("${path.module}/../docker/nginx/nginx.conf")
      docker_compose_b64     = filebase64("${path.module}/../docker/docker-compose.yml")
      guardrail_dockerfile_b64 = filebase64("${path.module}/../src/guardrail/Dockerfile")
      guardrail_main_b64       = filebase64("${path.module}/../src/guardrail/main.py")
      guardrail_req_b64        = filebase64("${path.module}/../src/guardrail/requirements.txt")
    })

  public_net {
    ipv4_enabled = true
    ipv6_enabled = true
  }
}

output "server_ip" {
  value = hcloud_server.node.ipv4_address
}