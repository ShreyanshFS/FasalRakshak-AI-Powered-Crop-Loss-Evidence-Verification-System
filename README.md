# FasalRakshak (फ़सल रक्षक)

## Current MVP

Farmers submit geotagged crop photos and incident details. Officials check photo quality, perceptual duplicates, GPS consistency and available Open-Meteo observations. Each decision requires an official. The evidence score helps prioritize review. It does not estimate loss or guarantee insurance eligibility. The untrained MobileNet head is disabled. Missing weather is shown as unavailable. No live SMS or automatic weather drafts are enabled by default.

The app uses Next.js 16, React 19, TypeScript, FastAPI, SQLAlchemy, PostgreSQL 16 with PostGIS and pgvector, Redis Streams, and private MinIO storage. The API process also runs the consumer. Start one API instance for this demo. The development specifications below describe longer-term goals.

## Local demonstration on Windows

For this existing checkout the isolated stack is called `fasalmvp`. It has its own ignored `backend/.env.local`, private bucket and ports 15432, 16379, 19000 and 19001. The original `backend/.env` and original volumes remain separate. Open PowerShell at the project root with Docker Desktop running. Use a fresh shell if Docker is absent from PATH.

On a **new checkout only**, install the prerequisites after approval. Use Node 24, Python 3.12 or newer and Docker Compose. The tested environment was Python 3.14.6 and Node 24.14.0. The root requirements list is incomplete. Use the backend package and the frontend lockfile.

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

In another PowerShell window at the root, run the frontend. The build needs Google Fonts access. For an already built checkout, start with the last command.

```powershell
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run start -- --hostname 127.0.0.1
```

Open [the app](http://localhost:3000), [readiness](http://127.0.0.1:8000/ready) and [API documentation](http://127.0.0.1:8000/docs). Public registration creates farmers. Sign in as the administrator via `POST /api/auth/login`. Use that access token as a Bearer credential on `POST /api/auth/admin/users` with name, phone, password, language and role `official`. The official can then sign in. Never paste tokens into support logs. For an interview, use separate browser profiles for the farmer and the official.

Submit a permitted field photo with the actual date, GPS and settlement details. After a first online visit, try offline submission. Reopen the app under the same farmer account when online. The official records a decision. Rejections need a reason. A verified claim allows the farmer to download supporting documentation. Admin batch export records an audit entry and excludes previously exported reports. It does not send a claim externally.

## Verification and recovery

Stop the demo API before running integration tests so there is only one consumer. The tests write accounts and reports to the isolated demonstration stack. They require permitted real photos larger than the threshold in `backend/tests/helpers/demo_images.py` under `evidence/` in `mvp-evidence`. On a new installation, start the API once to initialize the bucket and use the local MinIO console at `http://127.0.0.1:19001` to supply two photos. Never use a production bucket. The configured suite includes invalid files, concurrent retries, duplicate message delivery, authorization, PDF, spreadsheet and admin export checks.

```powershell
backend/venv/Scripts/python.exe backend/scripts/local_demo.py test
docker compose --env-file backend/.env.local -f backend/docker-compose.yml -p fasalmvp ps
```

A 503 from `/ready` identifies the missing dependency. Confirm the corresponding container, mapped port, credential and bucket. A 401 after session expiry requires the original farmer to sign in again. Keep browser storage intact until queued photos finish uploading. For a clean shutdown, stop the API and frontend with Ctrl+C and use `docker compose --env-file backend/.env.local -f backend/docker-compose.yml -p fasalmvp stop`. Preserve volumes.

## What the local demo verifies

A weather draft stays private to its farmer until submission. Confirmation updates the existing record, including when the same queued upload is retried. During a demonstration use the ordinary farmer form unless you have a genuine regional event. The scheduled monitor remains off.

An optional RGB photo can provide a visible-band vegetation estimate (VARI). It appears separately on review and export. Missing readings remain empty. Historical NDVI fields of uncertain origin are excluded from review. No multispectral claim has been validated. See the [public data audit](DATASET_AUDIT.md) for the scope of the available wheat labels.

Village contacts start opted out. The application checks consent at batch creation and again at dispatch. Keep SMS disabled. A provider throttle can lead to at most three total attempts. An uncertain delivery requires manual reconciliation. A live send and official PMFBY handoff both require separate approval.

### Local resource sample

A small Edge rehearsal used about 187 MiB for the API worker, 89 MiB for Next.js, 52 MiB for PostgreSQL, 5 MiB for Redis and 81 MiB for MinIO. PostgreSQL used about 20 MiB of disk. A sample of 36 objects totaled 2.27 MiB. These readings exclude the OS, build peaks, Docker VM, image layers and backups. Size storage from expected photo sizes and retention. Measure again with representative traffic before opening a pilot.

For a ₹0 interview demo, use the local setup above. [Vercel Hobby terms](https://vercel.com/legal/terms) limit use to personal or noncommercial projects. [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) lists an Arm allocation equivalent to 2 OCPUs and 12 GB memory and 200 GB combined boot and block storage. The measured small demo fits that memory allowance on paper. Capacity, Arm compatibility, HTTPS routing and recovery still need testing on the chosen host.

## Owner-operated deployment

1. Recheck [free VM availability](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) and [frontend plan terms](https://vercel.com/docs/plans/hobby). Validate Arm image support, disk quota and HTTPS before proceeding. Keep the local demo if any resource incurs costs. Free web services that sleep cannot ensure uninterrupted processing.
2. On a fresh compatible Linux host, install Docker with Compose, Python and a virtual environment. Transfer the reviewed source without local secrets, caches or test data. In `backend/` copy `../.env.example` to a new `.env` only if it does not exist. Fill all blank credentials with independent private URL-safe values, at least 32 random bytes each. The example builds the database and Redis URLs using dotenv interpolation. For external environment managers set their complete URLs directly.
3. Set `APP_ENV=production`, `CORS_ORIGINS` to the exact HTTPS frontend origins separated by commas, `MINIO_PUBLIC_ENDPOINT` to the public storage hostname without a scheme and `MINIO_PUBLIC_SECURE=true`. Set `MINIO_REGION` to match the bucket. Keep the SMS and weather monitoring switches false. The host API connects to loopback. Permit only HTTPS through a reverse proxy to the API and MinIO S3 endpoint, preserving the original signed Host header and path. Keep database, Redis and MinIO console private. Allow multipart uploads up to the two configured image limits plus form overhead. Use HTTPS for mobile camera, location and service workers.
4. Run these commands inside `backend/` on a fresh host. Keep the API under a process supervisor. Run migrations before starting the service.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
docker compose --env-file .env -p fasalproduction up -d --wait
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m scripts.bootstrap_admin
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

5. Set the frontend project root to `frontend`, framework to Next.js and `NEXT_PUBLIC_API_URL=https://YOUR-API-HOST/api` before building. Use `npm ci` and `npm run build`. A changed public URL requires a rebuild. Only public settings belong in the frontend.
6. Check the public readiness URL, login, allowed and forbidden origins, actual photo access, queue replay, review and PDF. Verify backups of both PostgreSQL and the private bucket by restoring them to isolated storage. Rehearse upgrades there before applying them to an existing database. Do not point this stack at an unversioned database without reconciling its schema. If a release fails, pause submissions, preserve new records, and restore the last compatible app version and matched database and object snapshots as needed.

The root `.env.example` and `frontend/.env.example` list deployment settings. Additional optional limits and thresholds are defined in `backend/app/config.py`. Keep credentials out of Git. Review retention, consent, shared device access and recovery with the pilot organizer before handling real participant data.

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
