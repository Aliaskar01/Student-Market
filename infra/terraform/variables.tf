variable "aws_region" {
  description = "AWS region for the Student Market k3s server"
  type        = string
  default     = "ap-south-1"
}

variable "environment" {
  description = "Deployment environment label"
  type        = string
  default     = "prod"
}

variable "instance_type" {
  description = "EC2 instance type (m7i-flex.large is Free-Tier-eligible in ap-south-1 with 2 vCPU / 8 GiB RAM)"
  type        = string
  default     = "m7i-flex.large"
}

variable "root_volume_size_gb" {
  description = "Encrypted gp3 root EBS volume size in GB (holds OS, k3s images, Postgres PVC, uploads PVC)"
  type        = number
  default     = 35
}

variable "ssh_public_key_path" {
  description = "Path to your local SSH public key uploaded to the EC2 key pair"
  type        = string
  default     = "~/.ssh/id_ed25519.pub"
}

variable "ssh_allowed_cidr" {
  description = "CIDR allowed to SSH (port 22) into the EC2 host. Restrict to YOUR_PUBLIC_IP/32."
  type        = string

  validation {
    condition     = can(cidrhost(var.ssh_allowed_cidr, 0))
    error_message = "ssh_allowed_cidr must be a valid IPv4 CIDR block, e.g. 203.0.113.10/32."
  }
}

variable "domain" {
  description = "Root domain claimed from Name.com (used for output DNS hints)"
  type        = string
  default     = "magnes.live"
}
