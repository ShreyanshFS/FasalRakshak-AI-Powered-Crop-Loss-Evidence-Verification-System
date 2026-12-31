# FasalRakshak (फ़सल रक्षक)

## Current MVP

Farmers submit geotagged crop photos and incident details. Officials check photo quality, perceptual duplicates, GPS consistency and available Open-Meteo observations. Each decision requires an official. New reports show the completed checks out of four and return `confidence_score: null`. Historical scores remain readable. Confirmed critical flags take priority, followed by errors or zero completed checks, then other claims. Within each group the oldest submission appears first. The untrained MobileNet head is disabled. Missing weather is shown as unavailable. No live SMS or automatic weather drafts are enabled by default.

The app uses Next.js 16, React 19, TypeScript, FastAPI, SQLAlchemy, PostgreSQL 16 with PostGIS and pgvector, Redis Streams, and private MinIO storage. The API process also runs the consumer. Start one API instance for this demo. The development specifications below describe longer-term goals.

## Local demonstration on Windows

For this existing checkout the isolated stack is called `fasalmvp`. It has its own ignored `backend/.env.local`, private bucket and ports 15432, 16379, 19000 and 19001. The original `backend/.env` and original volumes remain separate. Open PowerShell at the project root with Docker Desktop running. For this Windows install add the Docker CLI to the current shell if necessary.

```powershell
$env:Path = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin;$env:Path"
docker info --format '{{.ServerVersion}}'
```

On a **new checkout** install the prerequisites and initialize the demo once. On an existing checkout run the pip and npm installs after a dependency change. Skip venv creation and init if already set up. Use Node 24, Python 3.12 or newer and Docker Compose. The tested environment was Python 3.14.6 and Node 24.14.0. The root requirements.txt delegates to the backend package. For development use the extra test dependencies below. Run npm commands in frontend using its lockfile.

```powershell
py -m venv backend/venv
backend/venv/Scripts/python.exe -m pip install -e "./backend[dev]"
npm.cmd --prefix frontend ci
backend/venv/Scripts/python.exe backend/scripts/local_demo.py init
```

Start the local infrastructure and backend. Run the interactive admin command once to create your own account. Never put its password on the command line.

```powershell
docker compose --env-file backend/.env.local -f backend/docker-compose.yml -p fasalmvp up -d --wait
backend/venv/Scripts/python.exe backend/scripts/local_demo.py migrate
backend/venv/Scripts/python.exe backend/scripts/local_demo.py admin
backend/venv/Scripts/python.exe backend/scripts/local_demo.py api
```

In another PowerShell window at the root, run the frontend. The build uses bundled fonts. For an already built checkout, start with the last command.

```powershell
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run start -- --hostname 127.0.0.1
```

Open [the app](http://127.0.0.1:3000), [readiness](http://127.0.0.1:8000/ready) and [API documentation](http://127.0.0.1:8000/docs). Public registration creates farmers. For a local review, sign into the UI with the admin in a second browser profile. The admin also has review access. Use a phone of 7-20 characters and a password of at least 8 characters, up to 72 UTF-8 bytes. For separate official accounts use the API. Sign in as the administrator via `POST /api/auth/login`. Use that access token as a Bearer credential on `POST /api/auth/admin/users` with name, phone, password, language and role `official`. The official can then sign in. Never paste tokens into support logs. For an interview, use separate browser profiles for the farmer and the official.

Submit a permitted field photo with the actual date, GPS and settlement details. After a first online visit, try offline submission. Reopen the app under the same farmer account when online. The official records a decision. Rejections need a reason. A verified claim allows the farmer to download supporting documentation. Admin batch export records an audit entry and excludes previously exported reports. It does not send a claim externally.

## Verification and recovery

Run the following from the repository root in PowerShell. Start Docker Desktop in Linux container mode first. On this computer the executable is `$env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe`. Wait for `docker info` to show a server version.

The disposable runner needs three local images. If missing, build the PostgreSQL image with both PostGIS and pgvector and pull the other two once.

```powershell
docker info --format '{{.ServerVersion}} {{.OSType}}'
docker build -t fasalrakshak-postgres-local -f backend/docker/postgres.Dockerfile backend/docker
docker pull redis:7-alpine
docker pull minio/minio:latest
```

Run these checks with the installed backend virtual environment and frontend packages.

```powershell
backend/venv/Scripts/python.exe -B backend/scripts/disposable_tests.py
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
```

The runner starts new auto-removed containers on random loopback ports with no development volume mounts. It migrates an empty database, upgrades a second database from `006_rgb_vari` with two historical claims, tests a safe downgrade and verifies refusal when an unscored report exists. It seeds deterministic JPEG textures in its private bucket, disables external notifications and weather monitoring, directs weather requests to an unused loopback endpoint, runs pytest and stops only the containers it created. Use a local Docker context. Set `TEST_PG_IMAGE` to select another local PostGIS/pgvector image. For an interrupted run, inspect the printed ports before stopping any remaining test containers.

The demo stack is persistent and separate. Check it with `docker compose --env-file backend/.env.local -f backend/docker-compose.yml -p fasalmvp ps`.

A 503 from `/ready` identifies the missing dependency. Confirm the corresponding container, mapped port, credential and bucket. A 401 after session expiry requires the original farmer to sign in again. Keep browser storage intact until queued photos finish uploading. For a clean shutdown, stop the API and frontend with Ctrl+C and use `docker compose --env-file backend/.env.local -f backend/docker-compose.yml -p fasalmvp stop`. Preserve volumes.

## Configuration and limits

- The root [environment template](.env.example) is for a new host installation. Keep generated demo values in `backend/.env.local`. Never overwrite existing credentials. Configure the public API base in `frontend/.env.local` before building, for example `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api`. Inter and Outfit come from the frontend npm lockfile.
- Certificates, exported dates and date filters use IST. Both calendar days are included. An explicit timestamp keeps its exact boundary. Input without a timezone is interpreted as IST.
- Hindi certificate fields use Windows text shaping with Nirmala UI on this machine. On Linux provide a Devanagari font via `HINDI_FONT_PATH` and a Pillow build with RAQM. The shaped fields are embedded images and cannot be searched as PDF text. The certificate labels remain English.
- Only an official or admin may decide an under-review claim. An information request must return to review first. Verified and rejected decisions are final in this workflow. A separate correction or appeal workflow and farmer attachments after an information request are still unavailable.
- Evidence processing allows three attempts for job exceptions, with delays of 10 and 20 seconds plus worker polling. After exhaustion the original file reference remains available for manual review. Individual check errors go directly to manual review. Database outages and worker crashes can delay recovery.
- A PMFBY export records one handoff per claim. It does not deliver to an external office. Save the downloaded file securely because there is no server-side batch re-download. Legacy export detection checks the original structured audit entry.
- Migration `007_evidence_checks` refuses downgrade if any report has an unscored value or a check snapshot. Back up the database before upgrading. The disposable tests use synthetic fixtures and do not validate agricultural accuracy, live weather, SMS or a production deployment.

## What the local demo verifies

A weather draft stays private to its farmer until submission. Confirmation updates the existing record, including when the same queued upload is retried. During a demonstration use the ordinary farmer form unless you have a genuine regional event. The scheduled monitor remains off.

An optional RGB photo can provide a visible-band vegetation estimate (VARI). It appears separately on review and export. Missing readings remain empty. Historical NDVI fields of uncertain origin are excluded from review. No multispectral claim has been validated. See the [public data audit](DATASET_AUDIT.md) for the scope of the available wheat labels.

Village contacts start opted out. The application checks consent at batch creation and again at dispatch. Keep SMS disabled. A provider throttle can lead to at most three total attempts. An uncertain delivery requires manual reconciliation. A live send and official PMFBY handoff both require separate approval.

### Local resource sample

A small Edge rehearsal used about 187 MiB for the API worker, 89 MiB for Next.js, 52 MiB for PostgreSQL, 5 MiB for Redis and 81 MiB for MinIO. PostgreSQL used about 20 MiB of disk. A sample of 36 objects totaled 2.27 MiB. These readings exclude the OS, build peaks, Docker VM, image layers and backups. Size storage from expected photo sizes and retention. Measure again with representative traffic before opening a pilot.

## Free single-VM deployment after local review

Use a fresh Ubuntu 24.04 Arm VM in your Oracle Cloud home region. Select Always Free eligible VM.Standard.A1.Flex with 2 OCPUs, 12 GB RAM and a 50 GB boot disk, a public IPv4 address and an SSH key. Confirm zero estimated cost and available quota first. [Oracle quotas and idle reclamation](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) apply. If capacity is unavailable, keep running locally. Public cloud and Arm execution require a separate rehearsal.

1. Allow inbound TCP 22 only from your IP and TCP 80 and 443 publicly in the subnet security list. Point two DNS names (for example two free [Duck DNS](https://www.duckdns.org/) subdomains) to the VM IPv4. Wait for both to resolve. Caddy uses these for [automatic HTTPS](https://caddyserver.com/docs/automatic-https).
2. After reviewing your local changes, run this in PowerShell from the repo root. Use the VM IP and your actual key path. The archive uses the working tree, including uncommitted application files. It excludes local secrets and data.

```powershell
$ip = Read-Host "VM IPv4"
$key = Read-Host "SSH private key file path"
backend/venv/Scripts/python.exe -B release.py --package
scp -i $key fasal-release.tar.gz "ubuntu@${ip}:"
ssh -i $key "ubuntu@$ip"
```

3. In the SSH session install Docker, unpack the source, and enter the two names without schemes. The initializer creates backend/.env once with random credentials. Save a private backup. The Compose overlay supplies the internal service addresses. Keep the bucket name in sync with backend/Caddyfile.

```bash
set -e
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 python3
sudo systemctl enable --now docker
mkdir fasal
cd fasal
tar -xzf ../fasal-release.tar.gz
read -rp 'Application hostname: ' APP
read -rp 'Photo hostname: ' FILES
python3 release.py --init "$APP" "$FILES"
cd backend
stack() { sudo docker compose -p fasalproduction -f docker-compose.yml -f production.yml "$@"; }
stack up -d --build --wait --wait-timeout 300
stack exec api python -m scripts.bootstrap_admin
stack ps
curl --retry 10 --retry-all-errors --retry-delay 5 -fsS "https://$APP/ready"
```

4. Expect ready=true. If needed run `stack logs --tail 80 api proxy`. Open the application at the HTTPS hostname, register a farmer, submit an authorized photo and use a second browser profile for the admin review. Check photo access, decision and farmer PDF. Only Caddy publishes public ports. The API runs migrations before starting one worker. The frontend uses /api on the same origin. Private storage serves signed downloads through the second host.
5. Run `stack stop` to stop without deleting volumes. Recreate the shell function above after reconnecting from ~/fasal/backend. Before handling participant data, test restoration of the database, private bucket and credentials on a separate instance. Review access, consent, retention and abuse controls. Never apply a fresh install over an existing database.

## Later

Physical phone testing, live weather verification, field validation and training, SMS, official PMFBY transmission, appeals and a cloud restore rehearsal remain separate work.

## 📂 Pre-Coding Documentation Navigation

```
📁 Root Directory
├── 📄 README.md                        # Project overview & navigation map
├── 📄 PROJECT_VISION.md               # North star vision, core problem & key pillars
├── 📄 REQUIREMENTS.md                 # Functional (FR-F1 to FR-O4) & NFR requirements
├── 📄 ARCHITECTURE.md                 # Decoupled architecture, tier details & sequence diagram
├── 📄 DATABASE_DESIGN.md              # ER diagram & PostgreSQL / PostGIS DDL scripts
├── 📄 API_SPECIFICATION.md            # REST API endpoints & request/response schemas
├── 📄 UI_UX_SPECIFICATION.md          # Design system, Farmer PWA screens & Inspector Workspace
├── 📄 ML_SPECIFICATION.md             # CV backbone, blur metrics & composite scoring formula
├── 📄 CONSTRAINTS.md                  # Scope boundaries & technical guardrails
├── 📄 AI_INSTRUCTIONS.md              # Operating rules for AI coding assistants
├── 📄 ROADMAP.md                      # Phase-by-phase development roadmap
├── 📄 TASKS.md                        # Executable task backlog
├── 📄 DECISIONS.md                    # Architectural Decision Records (ADRs)
├── 📄 TESTING.md                      # API, AI pipeline & PWA testing strategy
├── 📄 SECURITY.md                     # RBAC policies, EXIF verification & security policy
└── 📄 ERROR_HANDLING.md               # Error payload standards & HTTP status codes
```

---

## 📝 License

Distributed under the MIT License. See `LICENSE` for more information.

<div align="center">
  <sub>Built for Smart India Hackathon (SIH) 2026 • FasalRakshak Team</sub>
</div>
