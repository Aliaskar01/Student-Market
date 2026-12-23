output "instance_id" {
  description = "EC2 instance ID"
  value       = aws_instance.k3s_server.id
}

output "elastic_ip" {
  description = "Static public IPv4 address for DNS and SSH"
  value       = aws_eip.k3s.public_ip
}

output "ssh_command" {
  description = "SSH command to connect to the server"
  value       = "ssh -i ${replace(var.ssh_public_key_path, ".pub", "")} ubuntu@${aws_eip.k3s.public_ip}"
}

output "kubectl_tunnel_command" {
  description = "Keep Kubernetes API port 6443 private by tunneling over SSH"
  value       = "ssh -N -L 6443:127.0.0.1:6443 -i ${replace(var.ssh_public_key_path, ".pub", "")} ubuntu@${aws_eip.k3s.public_ip}"
}

output "dns_a_records" {
  description = "Create these A records at Name.com (or Cloudflare)"
  value = {
    "@"    = aws_eip.k3s.public_ip
    "auth" = aws_eip.k3s.public_ip
  }
}

output "ansible_inventory_snippet" {
  description = "Copy into infra/ansible/inventory.ini"
  value       = <<-EOT
    [k3s_servers]
    student-market ansible_host=${aws_eip.k3s.public_ip} ansible_user=ubuntu ansible_ssh_private_key_file=${replace(var.ssh_public_key_path, ".pub", "")}
  EOT
}
