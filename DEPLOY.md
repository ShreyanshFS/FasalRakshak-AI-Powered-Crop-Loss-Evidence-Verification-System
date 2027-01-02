# Single-server deployment

Use a fresh VM and an empty production project. No demo accounts or claims are seeded. The API starts one worker with main's existing Redis consumer and weather monitor. Leave it at one replica. The damage model is off until you train it, so scores cover photo quality, weather and duplicate photos. An official reviews processed claims.

## Prepare the VM

1. In your home region, check [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) capacity and remaining quota. Choose an eligible Ampere A1 Flex VM, Ubuntu 24.04 ARM64, 2 OCPUs, 12 GB RAM and a 50 GB boot disk. Use an SSH key and a public IPv4 address. Proceed only if the console confirms zero cost including storage and networking. Capacity varies and idle VMs may be reclaimed.
2. Use a public subnet with an internet gateway. Allow inbound TCP 80 and 443 on the subnet/security group and host firewall, plus TCP 22 only from your management IP. Keep all other inbound ports closed. Allow outbound DNS and HTTPS for builds, certificates and weather. Keep time synchronization enabled.
3. Point two DNS A records (or two free dynamic DNS names) directly to that IP. Remove stale AAAA records. Use separate names for the app and photos. [Caddy](https://caddyserver.com/docs/automatic-https) redirects HTTP and obtains and renews certificates once both names resolve publicly.

## Transfer the reviewed files

From the deploy/setup worktree root in PowerShell, replace the IP and use the SSH key you configured. This includes uncommitted deployment files. Inspect the archive before transfer.

```powershell
$server = "ubuntu@YOUR_PUBLIC_IP"
tar -czf fasal.tar.gz --exclude=__pycache__ --exclude=".env*" backend/.dockerignore backend/Dockerfile backend/Caddyfile backend/docker-compose.yml backend/production.yml backend/docker/production-postgres.Dockerfile backend/app backend/pyproject.toml backend/scripts/__init__.py backend/scripts/bootstrap_admin.py frontend/.dockerignore frontend/Dockerfile frontend/package.json frontend/package-lock.json frontend/tsconfig.json frontend/next.config.ts frontend/postcss.config.mjs frontend/public frontend/src
tar -tzf fasal.tar.gz
scp fasal.tar.gz "${server}:"
ssh $server
```

## Start on Ubuntu

Run in Bash. Use Docker Compose v2.24.4 or newer for port overrides. Select two distinct fully qualified hostnames without scheme, path or port. Generate credentials once. Hex values keep passwords safe to embed in connection URLs.

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 openssl curl
sudo systemctl enable --now docker
sudo docker compose version
mkdir -p ~/fasal
tar -xzf ~/fasal.tar.gz -C ~/fasal
cd ~/fasal/backend
read -rp 'App hostname: ' app
read -rp 'Photo hostname: ' photos
(
  set -euC
  umask 077
  [[ $app != "$photos" && $app =~ ^[a-z0-9.-]+\.[a-z]+$ && $photos =~ ^[a-z0-9.-]+\.[a-z]+$ ]] || exit 1
  {
    echo "APP_HOST=$app"
    echo "FILES_HOST=$photos"
    for key in APP_SECRET_KEY POSTGRES_PASSWORD REDIS_PASSWORD MINIO_SECRET_KEY
    do
      value=$(openssl rand -hex 32)
      echo "$key=$value"
    done
    echo "MINIO_ACCESS_KEY=$(openssl rand -hex 10)"
  } > .env
)
```

Stop if generation fails. The block refuses to overwrite an existing file. Keep `backend/.env` private and backed up. Compose defaults the API's CORS allowlist to the app HTTPS origin. To allow additional trusted browser clients, set `CORS_ORIGINS=https://app.example.org,https://client.example.org` in that file with your exact origins and no trailing slashes. Never use a wildcard with credentials.

```bash
cd ~/fasal/backend
prod() {
  sudo docker compose -f docker-compose.yml -f production.yml "$@"
}
prod config --quiet
prod up -d --build --wait --wait-timeout 300
prod ps
curl --retry 10 --retry-all-errors --retry-delay 5 -fsS "https://$app/ready"
prod exec api python -m scripts.bootstrap_admin
```

Run the last command once after readiness succeeds. Enter a real name, ten-digit phone number and strong unique password. Use the admin account to provision officials. The API initializes extensions, tables and the private bucket on startup. No separate migration or seed command is required for a fresh install.

## Check and maintain

- Verify HTTP redirects to HTTPS and the app opens. The browser uses same-origin `/api`. Only Caddy publishes ports. A healthy `/ready` returns HTTP 200 with `ready` true. HTTP 503 lists failing checks for PostgreSQL, Redis, the storage bucket or consumer task. Check `prod logs --tail 80 api proxy` on failure. Readiness does not test external weather or public DNS.
- Verify a permitted claim photo opens through the photo hostname. The private bucket accepts signed GET links valid for one hour. Treat the entire link as a temporary credential. Refresh the report for a new link. Uploads go through the API. Exported evidence references remain internal storage identifiers.
- Recreate the Bash function above in new shells from ~/fasal/backend. Use `prod stop` to stop and `prod up -d --build --wait` after configuration changes. Keep the same project name and volume names. Never run `down -v` against live data. Back up .env and the PostgreSQL, Redis, MinIO and Caddy data volumes off-server with services stopped before updates. Test restore separately. Monitor free disk space and log growth.
