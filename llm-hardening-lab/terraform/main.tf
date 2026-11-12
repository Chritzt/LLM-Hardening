terraform {
  required_version = ">= 1.0.0"
  required_providers {
    hcloud = {
      source  = "hetznercloud/hcloud"
      version = "~> 1.45" 
    }
  }
}

resource "hcloud_server" "node" {
    name        = "llm-hardening-node"
    server_type = var.server_type
    image       = var.os_type
    location    = var.location
    ssh_keys    = [hcloud_ssh_key.default.id]

    user_data = file("${path.module}/../infra/cloud-init.yaml")

    public_net {
        ipv4_enabled = true
        ipv6_enabled = true
    }
}

output "server_ip" {
    value = hcloud_server.node.ipv4_address
}