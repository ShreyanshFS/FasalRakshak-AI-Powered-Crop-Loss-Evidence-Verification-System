> **Outdated.** This audit describes the project before version 1.3.0. See [CHANGELOG.md](CHANGELOG.md) for what has changed since.

# 1. EXECUTIVE STATUS

Overall development status: 
65%

Production readiness: 
Prototype / Partially Ready

Current phase: 
Phase 6 / 7 / 8 (Backend Logic Complete, Frontend Disconnected)

Highest-confidence completed area: 
Core Backend Architecture (FastAPI, PostGIS queries, AI Redis Pipeline, Open-Meteo Weather correlation).

Biggest incomplete area: 
Frontend Wiring & PWA (Phase 6 draft confirmation UI is broken; Phase 7 UI is missing entirely; Phase 8 robust sync engine is unused; Auth UI is missing).

Biggest blocker: 
The farmer draft confirmation flow (Phase 6.4) points to a non-existent frontend route (`/farmer/submit`), making weather-triggered drafts impossible to actually confirm and convert to real claims. 

IMPORTANT:
The percentage reflects that while the backend has rich, robust logic, the frontend UI has bypassed or ignored significant portions of Phase 5, 6, 7, and 8 development. 

# 2. DEVELOPMENT STATUS TABLE

| Area | Status | Completion | Evidence | Missing / Issue |
| ---- | ------ | ---------- | -------- | --------------- |
| Frontend | 🟡 PARTIALLY IMPLEMENTED | 60% | `farmer/page.tsx`, `dashboard/page.tsx`, `claims/page.tsx` | No real Auth UI (hardcoded bypasses used). Draft confirmation route missing. Phase 7 buttons missing. |
| Backend | ✅ FULLY IMPLEMENTED | 95% | `api/reports.py`, `main.py` | None |
| API | ✅ FULLY IMPLEMENTED | 95% | `api/auth.py`, `api/reports.py` | None |
| Database | ✅ FULLY IMPLEMENTED | 100% | `models/`, PostGIS `geo_queries.py` | None |
| Authentication | 🟠 IMPLEMENTED BUT NOT WIRED | 70% | `api/auth.py`, `rate_limiter.py` | Backend is highly secure (JWT, Redis rate limiting). Frontend has NO login UI; relies on hardcoded `performAutoLogin` scripts. |
| Authorization | ✅ FULLY IMPLEMENTED | 100% | `deps.py::require_role` | Strict role checks enforced on backend routes. |
| ML/AI | ✅ FULLY IMPLEMENTED | 95% | `ai_pipeline.py`, `cv_service.py` | Fully orchestrated via Redis streams. (Note: CV Model uses PyTorch MobileNetV3 stub with random weights, but architectural wiring is real). |
| Weather/Data services | ✅ FULLY IMPLEMENTED | 100% | `weather_service.py`, `weather_monitor.py` | Live Open-Meteo API connections for both historical correlation and proactive polling. |
| Workers | ✅ FULLY IMPLEMENTED | 100% | `consumer.py`, `weather_monitor.py` | Both run as background tasks on FastAPI lifespan. |
| Notifications/Alerts | 🟡 PARTIALLY IMPLEMENTED | 50% | `pradhan_notification.py` | DB models exist, populated during PMFBY batch. No actual delivery mechanism implemented. |
| Offline/PWA | 🟠 IMPLEMENTED BUT NOT WIRED | 50% | `sw.js`, `syncEngine.ts`, `OfflineProvider.tsx` | App shell caches correctly. Robust `syncEngine.ts` was built but is completely bypassed by the naive frontend form in `farmer/page.tsx`. |
| Sync | 🟠 IMPLEMENTED BUT NOT WIRED | 40% | `useOfflineClaimSubmit.ts` | Exists in codebase but is never imported by the actual form UI. |
| Security | ✅ FULLY IMPLEMENTED | 95% | `RateLimiter`, CORS, JWT | Strong backend foundations. |
| Testing | 🔴 MISSING | 10% | `tests/` directory | Only two basic unit tests exist. No integration or critical path testing. |
| Deployment | 🟡 PARTIALLY IMPLEMENTED | 50% | `docker-compose.yml` | Backend Docker setup exists; no frontend deployment config visible. |
| Documentation | ✅ FULLY IMPLEMENTED | 95% | Root markdown files | Comprehensive, but code has drifted from `TASKS.md` completion claims. |


# 3. COMPLETE FEATURE MATRIX

| Feature | Sub-feature | Status | Evidence/File | Dependency | Remaining Work |
| ------- | ----------- | ------ | ------------- | ---------- | -------------- |
| **Auth** | Backend JWT & Hashing | ✅ FULLY IMPLEMENTED | `auth_service.py`, `api/auth.py` | DB | None |
| **Auth** | Redis Rate Limiting | ✅ FULLY IMPLEMENTED | `rate_limiter.py` | Redis | None |
| **Auth** | Frontend Login/Register UI | 🔴 MISSING | `farmer/page.tsx` (Bypassed) | API | Build login/registration pages and remove hardcoded demo bypasses. |
| **Submissions** | Form Data Capture | ✅ FULLY IMPLEMENTED | `farmer/page.tsx` | Auth | None |
| **Submissions** | Image Capture & Geotagging | ✅ FULLY IMPLEMENTED | `farmer/page.tsx` | Browser APIs | None |
| **Submissions** | Image Upload | ✅ FULLY IMPLEMENTED | `reports.py::submit_loss_report` | MinIO | None |
| **AI Engine** | Image Quality/Blur Check | ✅ FULLY IMPLEMENTED | `cv_service.py::_compute_blur` | Image | None |
| **AI Engine** | pHash Duplicate Detection | ✅ FULLY IMPLEMENTED | `cv_service.py`, pgvector queries | Image, PostGIS | None |
| **AI Engine** | MobileNet Inference | ✅ FULLY IMPLEMENTED | `cv_service.py` | Image | Replace random head weights with trained weights. |
| **AI Engine** | Composite AI Scoring | ✅ FULLY IMPLEMENTED | `scoring_service.py` | CV, Weather | None |
| **AI Engine** | Auto-Judgment Routing | ✅ FULLY IMPLEMENTED | `ai_pipeline.py` | Score | None |
| **Weather** | Historical API Correlation | ✅ FULLY IMPLEMENTED | `weather_service.py` | Open-Meteo | None |
| **Weather** | Scheduled Polling Job | ✅ FULLY IMPLEMENTED | `weather_monitor.py` | Open-Meteo | None |
| **Weather** | PostGIS Farm Matching | ✅ FULLY IMPLEMENTED | `geo_queries.py::match_farms_to_weather_event` | DB | None |
| **Weather** | Automated Draft Generation | ✅ FULLY IMPLEMENTED | `draft_claim_service.py` | Matching | None |
| **Weather** | Farmer UI Draft Display | ✅ FULLY IMPLEMENTED | `claims/page.tsx::<DraftClaimCard>` | API | None |
| **Weather** | Convert Draft to Claim UI | ⚠️ BROKEN | `claims/page.tsx` | Frontend route | Fix broken `/farmer/submit?draft_id=` link and update form to send `draft_id`. |
| **Dashboard**| GIS Map Clustering | ✅ FULLY IMPLEMENTED | `reports.py::get_geo_summary`, `dashboard/page.tsx` | DB | None |
| **Dashboard**| AI Inbox Review | ✅ FULLY IMPLEMENTED | `dashboard/page.tsx` | API | None |
| **Dashboard**| Official Status Action | ✅ FULLY IMPLEMENTED | `dashboard/page.tsx` | API | None |
| **Export** | PMFBY Batch Compilation | 🟠 IMPLEMENTED BUT NOT WIRED | `pmfby_export_service.py`, `reports.py` | Backend | Add frontend UI button to call `/batch-export`. |
| **Export** | PDF Certificate Generation | 🟠 IMPLEMENTED BUT NOT WIRED | `certificate_service.py`, `reports.py` | Backend | Add frontend UI button to call `/{id}/certificate`. |
| **Offline** | Service Worker Shell | ✅ FULLY IMPLEMENTED | `sw.js`, `OfflineProvider.tsx` | Next.js | None |
| **Offline** | Background Sync Engine | 🟠 IMPLEMENTED BUT NOT WIRED | `syncEngine.ts`, `useOfflineClaimSubmit.ts` | SW | Wire hook into `farmer/page.tsx` form. |
| **Offline** | Sync UI Status Panel | 🟠 IMPLEMENTED BUT NOT WIRED | `SyncStatusPanel.tsx` | Sync Engine | Render inside `farmer/claims/page.tsx`. |
| **Drone** | Multispectral / NDVI | 🔴 MISSING | None | Phase 9 | Implement Schema, CV integration, and UI. |


# 4. FULLY COMPLETED

Feature: Core AI Verification Pipeline
Status: ✅ FULLY IMPLEMENTED
Evidence: `consumer.py`, `ai_pipeline.py`, `cv_service.py`, `weather_service.py`, `scoring_service.py`
Why considered complete: The pipeline correctly consumes Redis events, orchestrates image processing (Laplacian blur, pHash pgvector lookups, PyTorch inference), pulls real data from Open-Meteo, calculates the composite formula, updates the DB with anomaly flags, writes immutable case history records, and assigns AI auto-judgments.

Feature: GIS Dashboard Map
Status: ✅ FULLY IMPLEMENTED
Evidence: `dashboard/page.tsx::ClusteredMapComponent`, `reports.py::get_geo_summary`
Why considered complete: Backend uses sophisticated PostGIS `ST_SnapToGrid` and `ST_Centroid` functions to aggregate data, correctly omitting unconfirmed drafts. The frontend MapLibre GL implementation is fully interactive, colored by incident type, sizes clusters logarithmically, and provides weather narrative tooltips.


# 5. PARTIALLY COMPLETED

Feature: Proactive Weather-Triggered Claim Drafting (Phase 6)
Completed sub-parts: Background worker polling, PostGIS farm matching (`ST_DWithin`), automated draft row creation, display of drafts in Farmer Inbox.
Missing sub-parts: The actual conversion of a draft to a submitted claim.
Current implementation: The frontend `claims/page.tsx` displays drafts and provides a "click to confirm" link.
Required work to finish: The link points to `/farmer/submit?draft_id=X`, but the actual form is at `/farmer/page.tsx`. The form component must be updated to read `draft_id` from search params and append it to the `FormData` POST.
Dependencies/blockers: Frontend routing logic.


# 6. IMPLEMENTED BUT NOT ACTUALLY WIRED

Component: Background Sync Engine (Phase 8)
Location: `frontend/src/lib/offline/syncEngine.ts`, `useOfflineClaimSubmit.ts`
What exists: A robust background sync queue with exponential backoff and correct 4xx/5xx failure segregation.
Why it is not considered complete: `frontend/src/app/farmer/page.tsx` entirely ignores this codebase. It uses a naive `saveOfflineReport` function and a simple `window.addEventListener('online')` loop, defeating the purpose of the Background Sync API.
What needs to be connected: Replace the direct API fetch inside `farmer/page.tsx` with the `useOfflineClaimSubmit` hook.

Component: PMFBY Batch Export & Verification Certificates (Phase 7)
Location: `backend/app/api/reports.py` (`/batch-export`, `/{report_id}/certificate`)
What exists: Endpoints are fully functional, generate PDF binaries, and compile correct structured JSON datasets while injecting Village Pradhan notification rows.
Why it is not considered complete: There is no UI in `dashboard/page.tsx` or `claims/page.tsx` to ever call these endpoints.
What needs to be connected: Add "Download Certificate" buttons to the farmer/official inbox for verified claims, and a "Compile PMFBY Batch" action for Admins on the dashboard.

Component: Secure Authentication UI
Location: `backend/app/api/auth.py`
What exists: Highly secure Redis-backed rate limiting, JWT generation, password hashing, and role checks.
Why it is not considered complete: The frontend uses hardcoded `DEMO_PHONE` and `DEMO_PASS` credentials directly inside `useEffect` blocks to bypass login entirely.
What needs to be connected: Create actual `/login` and `/register` routes on the frontend.


# 7. MISSING FUNCTIONALITY

**CRITICAL**
- Frontend Login / Registration UI.
- Phase 6 Draft Confirmation Frontend UI (Form does not support or route to `draft_id`).

**HIGH**
- Phase 7 UI (Missing buttons to trigger Backend Batch Export and PDF generation).
- Phase 8 Sync Panel UI (Needs to be surfaced in the farmer inbox).

**MEDIUM**
- Meaningful automated test coverage (`pytest` suite is mostly empty).
- Phase 9 Drone / Multispectral Evidence Integration (Not started).

**LOW**
- Actual Village Pradhan SMS/Email delivery (Only DB rows are currently inserted).


# 8. BROKEN / DEFECTIVE FUNCTIONALITY

Issue: Farmer Draft Confirmation Flow (Phase 6)
Location: `frontend/src/app/farmer/claims/page.tsx` (Line 95)
Expected behavior: Clicking a draft claim takes the farmer to the submission form with the `draft_id` pre-populated.
Actual behavior: The link points to `/farmer/submit?draft_id=...`, but that route does not exist. The form is located at `/farmer/page.tsx`, and it contains no logic to handle `draft_id`.
Impact: Farmers cannot confirm AI-drafted weather claims, stranding them permanently in `pending_farmer_confirmation`.
Likely cause: Frontend routing mismatch during Phase 6 development.
Required fix: Move `farmer/page.tsx` to `farmer/submit/page.tsx` or fix the link. Add `useSearchParams` to the form to read `draft_id` and append it to the `FormData` POST.


# 9. PHASE-BY-PHASE STATUS

Phase: Milestone 1-4 (Foundation, Core Backend, Web App UI, AI Pipeline)
Target: Core platform
Completed: 100%
Evidence: API structure, UI layout, fully functional background workers.

Phase: Phase 5 (Identity & Access Hardening)
Target: Secure DB-backed auth, rate limits.
Completed: 80%
Partial: Backend fully secure. Frontend missing UI.
Missing: Login/Register screens.
Completion estimate: 2-3 hours.
Evidence: `auth.py`, `rate_limiter.py` exist. Hardcoded demo bypasses in `farmer/page.tsx`.

Phase: Phase 6 (Weather-Triggered Claim Drafting)
Target: Proactive drafts.
Completed: 80%
Partial: Worker, geo-queries, DB logic works.
Broken: Frontend draft confirmation flow.
Completion estimate: 1 hour (routing fix).
Evidence: `weather_monitor.py` active; `farmer/claims/page.tsx` link broken.

Phase: Phase 7 (PMFBY Handoff & Certificates)
Target: Data export and PDF generation.
Completed: 70%
Partial: Backend complete.
Missing: Frontend UI buttons.
Completion estimate: 1-2 hours.
Evidence: Endpoints exist in `reports.py`, but are not called anywhere in `frontend/src`.

Phase: Phase 8 (Offline-First / PWA)
Target: Offline claim queuing and background sync.
Completed: 60%
Partial: Service worker caches shell. `syncEngine.ts` built but disconnected.
Missing: Form wiring.
Completion estimate: 2 hours.
Evidence: Naive offline logic used in `farmer/page.tsx` instead of the Phase 8 engine.

Phase: Phase 9 (Multispectral / Drone AI)
Target: Support drone metadata and NDVI scoring.
Missing: 100%

PHASES FULLY COMPLETE:
Milestones 1-4.

CURRENT ACTIVE PHASE:
Phase 6 / 7 / 8 Frontend Wiring

PHASES NOT READY TO START:
Phase 9.


# 10. REMAINING DEVELOPMENT TREE

Phase 6-8 Integration
├── Phase 6: Weather Draft Frontend Fix
│   ├── Rename/Route farmer form to capture URL params.
│   └── Append `draft_id` to `FormData` on submit.
├── Phase 7: PMFBY & Certificate UI
│   ├── Add "Generate PDF" button to Dashboard Case Drawer.
│   ├── Add "Download PDF" button to Farmer Inbox for Verified claims.
│   └── Add "Compile PMFBY Batch" admin action to Dashboard.
├── Phase 8: Offline Sync Engine Wiring
│   ├── Replace `lib/db.ts` usage in `farmer/page.tsx` with `useOfflineClaimSubmit`.
│   └── Render `<SyncStatusPanel />` natively in `farmer/claims/page.tsx`.
└── Phase 5: Authentication UI
    ├── Build `/login` page.
    ├── Build `/register` page.
    └── Remove `performAutoLogin` hardcodes.

Phase 9: Multispectral Drone AI
├── Schema Updates (`drone_image_url`, `ndvi_score`).
├── Backend Logic (Update confidence score formula).
└── Frontend UI (Upload drone imagery option).


# 11. REQUIREMENT VS IMPLEMENTATION MISMATCH

| Requirement | Expected | Actual | Gap | Severity |
| ----------- | -------- | ------ | --- | -------- |
| FR-F1 | Farmers log in using phone number. | Hardcoded demo bypass logic. | No Login UI exists. | CRITICAL |
| Phase 6.4 | Drafts converted to submitted claims. | Link points to 404 route; form ignores ID. | Draft confirmation impossible. | HIGH |
| Phase 8.3/8.4 | Background Sync Engine uploads claims. | Form uses naive loop instead of `syncEngine.ts`. | Robust sync bypassed. | HIGH |
| Phase 7.2 | PDF certificates generated. | Backend endpoint exists, no UI to call it. | Disconnected feature. | MEDIUM |


# 12. DEAD / UNUSED / DISCONNECTED CODE

1. `frontend/src/lib/offline/syncEngine.ts` (Dead code, bypassed by naive implementation).
2. `frontend/src/lib/offline/useOfflineClaimSubmit.ts` (Never imported in the main form).
3. `backend/app/api/reports.py` -> `batch_export_pmfby_handoff` (Endpoint never called by frontend).
4. `backend/app/api/reports.py` -> `get_report_certificate` (Endpoint never called by frontend).


# 13. MOCK / PLACEHOLDER / HARDCODED LOGIC

1. `frontend/src/app/farmer/page.tsx` -> `performAutoLogin()` hardcodes `DEMO_PHONE` and `DEMO_PASS`.
2. `frontend/src/app/dashboard/page.tsx` -> `ensureOfficialAuth()` hardcodes `OFFICIAL_PHONE` and `OFFICIAL_PASS`.
3. `backend/app/services/cv_service.py` -> `mobilenet_v3_small` uses randomly initialized head weights instead of fine-tuned weights (acceptable per SIH ML Spec prototype rules, but remains a stub).


# 14. SECURITY FINDINGS

| Severity | Finding | Location | Risk | Fix |
| -------- | ------- | -------- | ---- | --- |
| CRITICAL | Hardcoded Authentication Bypass | `farmer/page.tsx`, `dashboard/page.tsx` | Anyone accessing the frontend is automatically logged into the demo accounts. | Implement real auth UI screens and delete `useEffect` auto-logins. |


# 15. TESTING GAPS

- The `backend/tests/` directory contains only two basic tests (`test_rate_limiter.py`, `test_upload_validation.py`). 
- There are ZERO integration tests verifying the AI Pipeline, PostGIS farm matching, or Open-Meteo API parsing.
- The entire frontend is untested.


# 16. FINAL "WHAT IS ACTUALLY DONE?"

✅ Fully Done:
Backend API architecture, Database schemas, Spatial PostGIS clustering, Open-Meteo polling & historical correlation, Redis AI Worker Pipeline (blur, pHash pgvector matching, MobileNet inference orchestrator), Server-side Auth/Rate Limiting.

🟡 Partially Done:
Frontend (Dashboard UI and Farmer forms exist, but lack auth screens and have broken links).

🟠 Exists but Not Integrated/Proven:
Phase 8 PWA Background Sync Engine (Bypassed).
Phase 7 PMFBY Exports & PDF Certificates (No UI).

⚠️ Broken:
Phase 6.4 Weather Draft Confirmation (Route mismatch + missing form data binding).

🔴 Missing:
Login/Registration UI. Phase 9 Drone Evidence integration. Real integration tests.

🚧 Remaining Development:
Fixing broken routes, wiring Phase 7 UI, wiring Phase 8 sync engine, building Auth UI, and executing Phase 9.


# 17. NEXT DEVELOPMENT PRIORITY

1. **Fix Draft Confirmation Routing (Phase 6):** Ensure `<DraftClaimCard>` points to the correct form route and that the form reads/appends `draft_id`. (Unblocks core weather feature).
2. **Wire PWA Sync Engine (Phase 8):** Replace the naive IndexedDB logic in `farmer/page.tsx` with the existing `useOfflineClaimSubmit` hook.
3. **Build Auth UI (Phase 5):** Remove hardcoded `performAutoLogin` scripts and build real `/login` and `/register` components.
4. **Wire PMFBY Export & Certificates (Phase 7):** Add buttons to the Official Dashboard to call the existing `/batch-export` and `/{id}/certificate` endpoints.
5. **Implement Phase 9 Schema:** Add `drone_image_url` and `ndvi_score` to DB models.
6. **Integrate Phase 9 API:** Update `/api/reports/submit` to accept Drone imagery options.
7. **Update AI Scoring (Phase 9):** Factor NDVI scores into the `scoring_service.py` calculation.
8. **Add Drone UI (Phase 9):** Update farmer portal to allow Drone upload selection.
9. **Write Integration Tests:** specifically for `draft_claim_service.py` to ensure spatial matching behaves predictably in CI.
10. **Fine-tune CV Model:** Replace random MobileNetV3 weights with a trained `.pt` model file for final SIH presentation.
