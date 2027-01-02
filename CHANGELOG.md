# CHANGELOG: FasalRakshak

## [1.3.0-mvp] - 2027-01-02

### Fixed
- Claims no longer get stuck in `submitted`. Failed processing is retried, then sent to an official for manual review. Lost queue events are recovered.
- Frost claims are scored on the night's minimum temperature, not the day's maximum. Missing weather data is no longer replaced with made-up values.
- An ongoing storm creates one draft claim per farm, not one every hour.
- The offline queue retries after network errors and signing in again. Resending a claim never creates a second one.
- Weather alerts create draft claims again. Matching farms to a saved alert failed with "invalid geometry".
- The officials' map uses OpenFreeMap, because the old tile provider now needs an API key. Claims show on it even if the tiles do not load.
- A failed address lookup no longer fills in "Demo Village, Karnal".
- `docker compose up` works again: MinIO and the old PostGIS base image are no longer available from their previous sources.

### Added
- Date of damage, description and editable address in the farmer form.
- Certificate downloads, dashboard search, and an admin page for PMFBY export and official accounts.
- Warnings when a photo's own GPS or date does not match the claim.
- `scripts/train_damage_model.py`. Until a model is trained, the app makes no damage predictions.

## [1.2.0-phase7-pmfby-handoff] - 2026-08-20

### Added
- Completed Phase 7 (PMFBY Handoff & Village Pradhan Notification).
- Added `VillageContact` and `PradhanNotification` schemas and seed data (7.1).
- Implemented Verification Certificate Generation (PDF) and the `GET /api/reports/{id}/certificate` endpoint (7.2).
- Built PMFBY batch compilation data export service and the `POST /api/reports/batch-export` endpoint (7.3).
- Implemented Pradhan notification record generation upon batch verification (7.4).

## [1.1.0-phase5-auth] - 2026-08-18

### Added
- Completed Phase 5.1 (Password & Token Foundations): Implemented bcrypt password hashing, short-lived JWT access tokens, and securely hashed refresh tokens with full issuance/refresh/revocation lifecycle.
- Completed Phase 5.2 (Role Separation & Admin-Gated Accounts): Restricted public registration strictly to farmers. Built secure, admin-gated endpoint (`POST /api/auth/admin/users`) for creating official and admin accounts.
- Completed Phase 5.3 (Brute-Force Protection): Implemented Redis-backed Rate Limiter blocking excessive failed logins based on IP + Phone combinations.
- Completed Phase 5.4 (Hardening Audit): Enforced Pydantic validation on all routes, validated file upload schemas/types, ensuring no raw SQL execution exists.
- Completed Phase 5.5 (Auth Audit Logging): Added `audit_service.py` tracking login success/failures and account creations.

### Planned
- Added Phase 5 (Secure Identity & Access Hardening), Phase 6 (Proactive Weather-Triggered Claim Drafting), and Phase 7 (PMFBY Handoff & Village Pradhan Notification) to the project roadmap and documentation.
- Specified new architectural components: Weather-Monitoring Job, Certificate Generation Service, PMFBY Export, and Identity Hardening.
- Added `pending_farmer_confirmation` status and `village_contacts` schema to database design.
- Drafted new API endpoint specs for official registration, certificate export, and batch compilation.
- Added granular sub-part breakdowns (5.1-5.5, 6.1-6.4, 7.1-7.4) for Phases 5, 6, and 7 to the roadmap and tasks to support parallel and incremental development.

## [1.0.0-foundation] - 2026-08-15

### Added
- Created complete pre-coding documentation foundation:
  - [`README.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/README.md)
  - [`PROJECT_VISION.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/PROJECT_VISION.md)
  - [`REQUIREMENTS.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/REQUIREMENTS.md)
  - [`ARCHITECTURE.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/ARCHITECTURE.md)
  - [`DATABASE_DESIGN.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/DATABASE_DESIGN.md)
  - [`API_SPECIFICATION.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/API_SPECIFICATION.md)
  - [`UI_UX_SPECIFICATION.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/UI_UX_SPECIFICATION.md)
  - [`ML_SPECIFICATION.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/ML_SPECIFICATION.md)
  - [`CONSTRAINTS.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/CONSTRAINTS.md)
  - [`AI_INSTRUCTIONS.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/AI_INSTRUCTIONS.md)
  - [`ROADMAP.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/ROADMAP.md)
  - [`TASKS.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/TASKS.md)
  - [`DECISIONS.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/DECISIONS.md)
  - [`TESTING.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/TESTING.md)
  - [`SECURITY.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/SECURITY.md)
  - [`ERROR_HANDLING.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/ERROR_HANDLING.md)
---

## [1.0.1-bugfix] - 2026-08-16

### Fixed

- **Redis Stream Consumer — socket_timeout mismatch** (ackend/app/workers/consumer.py)
  - The xreadgroup call was configured with lock=5000 (5 s) but the ioredis client had no
    explicit socket_timeout, causing the Python client to raise
    
edis.exceptions.TimeoutError: Timeout reading from localhost:6379 every ~3 s in an infinite
    retry loop before Redis could respond.
  - **Fix:** Added socket_timeout=None to the dedicated ioredis.from_url(...) instantiation
    inside 
un_consumer(). This client is local to the consumer and not shared with non-blocking
    callers, so global timeout behaviour is unchanged.

- **pgvector duplicate-search query — operator type mismatch** (ackend/app/services/cv_service.py)
  - After the Redis fix, the AI pipeline crashed on the perceptual-hash duplicate lookup with:
    operator does not exist: vector <-> character varying
    because syncpg inferred the :vec bind parameter as VARCHAR.
  - **Fix:** Replaced :vec::vector (which confused SQLAlchemy text() parser, causing KeyError: vec)
    with standard SQL CAST(:vec AS vector) so both SQLAlchemy and asyncpg resolve the type correctly.

### Verified (runtime logs — 2026-08-16 12:18 IST)

Full AI pipeline executed end-to-end for report 362c2044-176a-4e8f-98b0-8fdfd2fb1fa6:

| Step | Result |
|---|---|
| Redis consumer idle (no TimeoutError) | ✅ |
| pgvector duplicate search | ✅ No duplicate found |
| Open-Meteo weather fetch | ✅ 12.8 mm rain, 30.4 °C, 7.3 km/h wind |
| Confidence score written | ✅ 63.22 |
| AI assessment inserted | ✅ Wheat_Healthy / No Visible Damage (24.13% confidence) |
| Evidence record inserted | ✅ pHash a3ce68a98792f0dc, quality score 100.0 |
| Weather event inserted | ✅ Normal / Mild, anomaly score 59.1 |
| Report status updated | ✅ under_review |
| Redis stream message ACKed | ✅ |
