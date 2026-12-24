# Student Market — Production Infrastructure Runbook

Stack: **AWS EC2 (`m7i-flex.large`, `ap-south-1`)** + **Terraform** + **Ansible (via WSL Ubuntu)** + **`k3s` (Traefik Ingress)** + **plain Kubernetes manifests (`infra/k8s/`)** + **`cert-manager` (Let's Encrypt TLS)** + **Brevo SMTP** + **Name.com DNS**.

> **Secrets rule:** Never commit real passwords, SSH keys, `terraform.tfvars`, `*.tfstate`, `inventory.ini`, or `02-secret.yaml`. They are listed in `.gitignore`.

---

## 1. Prerequisites

- **Windows tools:** `terraform`, `aws`, `kubectl`, `gh`, `docker`
- **Ansible:** Runs from **WSL Ubuntu** (Ansible's control node does not run natively on Windows).
  ```bash
  wsl -d Ubuntu
  sudo apt update && sudo apt install -y ansible python3-pip
  ansible-galaxy collection install ansible.posix
  ```
- **AWS CLI credentials:**
  ```powershell
  aws configure
  # Region: ap-south-1
  # Output: json
  ```
- **SSH key pair** (if you don't have one):
  ```powershell
  ssh-keygen -t ed25519
  ```

---

## 2. Provision AWS Server with Terraform (Windows PowerShell)

```powershell
cd infra\terraform
Copy-Item terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars: set ssh_allowed_cidr to YOUR_IP/32 and domain to your Name.com domain.
terraform init
terraform plan
terraform apply
```

Note the outputs:
- `elastic_ip` — static IPv4 address for DNS and SSH
- `ansible_inventory_snippet` — paste into `infra/ansible/inventory.ini`

---

## 3. Point Your Name.com Domain (Do Before TLS!)

Create two **`A`** records pointing to `elastic_ip`:
- `@` → `<elastic_ip>`
- `auth` → `<elastic_ip>`

*(Recommended: put DNS on free Cloudflare DNS or configure directly in Name.com. Add Brevo's SPF/DKIM records too so OTP emails land in `@kbtu.kz` inboxes, not spam.)*

---

## 4. Bootstrap `k3s` + `cert-manager` with Ansible (WSL Ubuntu)

```bash
cd "/mnt/d/ITPM Project/Student-Market/infra/ansible"
cp inventory.ini.example inventory.ini
# Paste Terraform's ansible_inventory_snippet into inventory.ini
# (Use WSL-accessible key path, e.g. ~/.ssh/id_ed25519 with chmod 600!)
ansible-playbook playbook.yml
```

What this configures safely & idempotently:
- 4 GB swap file (`vm.swappiness=10`) for comfortable RAM headroom on `t3.medium`
- `k3s` single-node cluster with built-in Traefik Ingress & `local-path` PVCs
- `cert-manager` `v1.22.0` (plain official YAML manifest, no Helm)

---

## 5. Build & Push Production Images (Docker Hub: `bolatjb`)

```powershell
docker login
docker build -f backend/Dockerfile.prod -t bolatjb/student-market-backend:latest ./backend
docker build -f frontend/Dockerfile.prod -t bolatjb/student-market-frontend:latest ./frontend
docker push bolatjb/student-market-backend:latest
docker push bolatjb/student-market-frontend:latest
```

*(Make sure both repositories on Docker Hub are public — or add a Kubernetes `imagePullSecret` if you keep them private.)*

---

## 6. Deploy Kubernetes Manifests

`magnes.live`, `auth.magnes.live`, `b_zhakanov@kbtu.kz`, and Docker Hub `bolatjb/*` are already configured in `infra/k8s/`.

1. Open an SSH tunnel to keep port `6443` private (or run `kubectl` directly over SSH on the server):
   ```powershell
   # Option A: SSH onto server and pull repo / copy manifests
   # Option B: Tunnel port 6443 locally (from terraform output `kubectl_tunnel_command`)
   ```
3. Create namespace, realm ConfigMap, and Secret (never committed to Git):
   ```bash
   kubectl apply -f infra/k8s/00-namespace.yaml

   kubectl -n student-market create configmap keycloak-realm \
     --from-file=realm-export.json=keycloak/realm-export.json \
     --dry-run=client -o yaml | kubectl apply -f -

   cp infra/k8s/02-secret.example.yaml infra/k8s/02-secret.yaml
   # Edit infra/k8s/02-secret.yaml (gitignored) with strong passwords + Brevo SMTP key
   kubectl apply -f infra/k8s/02-secret.yaml
   ```
4. Apply the full stack:
   ```bash
   kubectl apply -k infra/k8s
   kubectl -n student-market get pods,svc,ingress,certificate -w
   ```

## 7. Verify Production Health

- `https://<your-domain>/` — Student Market UI + new favicon & navbar logo
- `https://<your-domain>/api/health` — backend healthy
- `https://auth.<your-domain>/realms/student-marketplace/.well-known/openid-configuration` — Keycloak OIDC metadata
- Register with a university email → confirm 6-digit OTP arrives via Brevo
- Upload a listing photo → verify it persists across `kubectl rollout restart deploy/backend -n student-market`
- Open two accounts → test real-time WebSocket chat (`wss://<your-domain>/api/ws/chats`)

## 8. Tear Down (Stop Spending Credits)

```powershell
cd infra\terraform
terraform destroy
```
