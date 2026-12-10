output "public_ip" {
  description = "Public IP of the VM."
  value       = oci_core_instance.this.public_ip
}

output "mcp_url" {
  description = "MCP streamable-http endpoint (plain HTTP, no auth; put TLS and auth in front, see docs/CLIENTS.md)."
  value       = "http://${oci_core_instance.this.public_ip}:${var.mcp_port}/mcp"
}

output "ssh_command" {
  description = "SSH into the VM."
  value       = "ssh ubuntu@${oci_core_instance.this.public_ip}"
}
