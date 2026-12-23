data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

# Latest Ubuntu 24.04 LTS (Noble) x86_64 AMI from Canonical
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"]

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

resource "aws_key_pair" "deployer" {
  key_name   = "student-market-${var.environment}-key"
  public_key = file(pathexpand(var.ssh_public_key_path))
}

resource "aws_security_group" "k3s" {
  name        = "student-market-${var.environment}-k3s-sg"
  description = "Minimal ingress for single-node k3s (Traefik HTTP/HTTPS + restricted SSH)"
  vpc_id      = data.aws_vpc.default.id

  # SSH restricted to your IP only (also used as tunnel for kubectl port 6443)
  ingress {
    description = "SSH access"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.ssh_allowed_cidr]
  }

  # HTTP (Let's Encrypt HTTP-01 challenge + HTTPS redirect)
  ingress {
    description = "HTTP"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # HTTPS (Student Market app, API, WebSockets, Keycloak)
  ingress {
    description = "HTTPS"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "Allow all outbound traffic"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "student-market-${var.environment}-k3s-sg"
  }
}

resource "aws_instance" "k3s_server" {
  ami                         = data.aws_ami.ubuntu.id
  instance_type               = var.instance_type
  subnet_id                   = data.aws_subnets.default.ids[0]
  vpc_security_group_ids      = [aws_security_group.k3s.id]
  key_name                    = aws_key_pair.deployer.key_name
  associate_public_ip_address = true

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.root_volume_size_gb
    encrypted             = true
    delete_on_termination = true
  }

  tags = {
    Name = "student-market-${var.environment}-k3s"
  }
}

resource "aws_eip" "k3s" {
  domain = "vpc"

  tags = {
    Name = "student-market-${var.environment}-eip"
  }
}

resource "aws_eip_association" "k3s" {
  instance_id   = aws_instance.k3s_server.id
  allocation_id = aws_eip.k3s.id
}
