# EXECUTABLE TASKS & BACKLOG: FasalRakshak

**Status key:** `[x]` = done and runtime-verified (real test/query/response observed) · `[~]` = code-complete, NOT yet runtime-verified · `[ ]` = not started/incomplete.

## Milestone 1: Foundation & Pre-Coding Documentation
- [x] Read and extract requirements from `IMP Doc` directory.
- [x] Create core documentation files (`README.md`, `PROJECT_VISION.md`, `REQUIREMENTS.md`, `ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `CONSTRAINTS.md`, `AI_INSTRUCTIONS.md`, `ROADMAP.md`).
- [x] Create specialized specification files (`API_SPECIFICATION.md`, `UI_UX_SPECIFICATION.md`, `ML_SPECIFICATION.md`, `DECISIONS.md`, `TESTING.md`, `SECURITY.md`, `ERROR_HANDLING.md`).

---

## Milestone 2: AI Engine & Backend Core
- [x] Build Python FastAPI application structure.
- [x] Implement OpenCV Laplacian blur detection engine.
- [x] Implement Perceptual Image Hashing (`pHash`) for duplicate audit.
- [x] Implement Open-Meteo weather API correlation engine.
- [x] Implement composite AI confidence scoring engine.
- [x] Implement AI auto-judgment (auto_approved/auto_rejected) based on score thresholds.

---

## Milestone 3: Web Application Frontend
- [x] Initialize Next.js 14 Web Application with TypeScript & Tailwind CSS.
- [x] Build responsive dual interface (Official Verification Inbox + Farmer PWA Reporting Wizard).
- [x] Integrate frontend with backend API (`http://localhost:8000/api`).

---

## Phase 5: Secure Identity & Access Hardening
- [x] Rebuild auth system (database-backed, role-separated).
- [x] Implement admin-created/invite-gated flow for Official accounts.
- [x] Add Argon2/bcrypt password hashing.
- [x] Implement short-lived JWT access and refresh tokens, plus token revocation.
- [x] Add Redis-backed rate limiting to auth endpoints.
- [x] Perform input validation, SQL injection audit, and file upload hardening.
- [x] Restrict CORS and extend audit logging for auth events.
- [x] **5.1 — Password & Token Foundations**
  - [x] Argon2/bcrypt password hashing on register/login.
  - [x] Short-lived access tokens (15-30 min) + refresh token issuance and refresh endpoint.
  - [x] JWT secret loaded from `.env`, never hardcoded.
  - [x] Done when: register → login → refresh token cycle works end-to-end, verified with real requests.
- [x] **5.2 — Role Separation & Admin-Gated Official Accounts**
  - [x] Public `/auth/register` locked to farmer role only.
  - [x] Admin-only endpoint or invite-code mechanism for creating official accounts.
  - [x] Server-side role checks as middleware/dependency on all official-only routes.
  - [x] Done when: public registration as "official" is rejected; an admin-created official account can log in and access official-only routes.
- [x] **5.3 — Brute-Force Protection & Token Revocation**
  - [x] Redis-backed rate limiting on `/auth/login` and `/auth/register`.
  - [x] Logout with token revocation (blocklist or equivalent).
  - [x] Done when: rapid repeated login attempts get rate-limited; a logged-out token is rejected on next use.
- [x] **5.4 — Input/Injection/Upload Hardening Audit**
  - [x] Audit every endpoint for Pydantic validation coverage.
  - [x] Confirm no raw SQL string interpolation anywhere.
  - [x] Confirm file upload validation (type/size/content).
  - [x] CORS restricted to explicit allowed origins.
  - [x] Done when: a full endpoint validation report is produced and any gap found is fixed and re-verified.
- [x] **5.5 — Auth Audit Logging**
  - [x] Extend `case_history` pattern (or add a parallel `auth_audit_log`) for login successes, failures, and role changes.
  - [x] Done when: failed and successful logins both produce real, queryable log entries.

---

## Phase 6: Proactive Weather-Triggered Claim Drafting
- [~] Build scheduled Open-Meteo monitoring job for severe weather.
- [~] Define triggering event thresholds for automated claim drafts.
- [~] Implement PostGIS spatial query to match farms to severe weather events.
- [~] Add `pending_farmer_confirmation` claim status and logic.
- [~] Build farmer in-app notification system for draft claims.
- [~] Implement GPS-verified conversion flow from draft to `submitted` claim.
- [~] **6.1 — Weather Monitoring Job (Detection Only)**
  - [x] Scheduled/background job polling Open-Meteo for severe weather signals across regions with registered farms. *(`backend/app/workers/weather_monitor.py`, calls live Open-Meteo API)*
  - [x] Defined, documented thresholds for a triggering event. *(`app.config.settings`: `weather_severe_rainfall_mm`, `weather_severe_wind_kmh`)*
  - [x] Detection/creation separation. *(Re-verified by direct code read: `weather_monitor_service.py::poll_weather_for_all_regions` only writes `WeatherEvent` rows, never touches `LossReport`. The worker `weather_monitor.py` chains detection + draft-generation in one loop by deliberate design — documented rationale, not a violation.)*
  - [ ] **OPEN QUESTION (needs model file):** `_existing_unprocessed_nearby` calls `ST_DWithin(..., settings.weather_grid_size_degrees)`. If `WeatherEvent.location` is a `geography` column, `ST_DWithin` expects meters, not degrees — dedup radius could be silently wrong. Confirm column type in the model.
  - [ ] Done when: the job correctly detects and logs a real severe-weather event using live Open-Meteo data. **Not runtime-verified — no Docker/DB access to confirm.**
- [~] **6.2 — Affected-Area Farm Matching**
  - [x] PostGIS spatial query to find farms within a detected event's affected radius. *(`func.ST_DWithin` in `weather_monitor_service.py`; radius matching in `db/geo_queries.py`)*
  - [ ] Done when: given a test event, the correct set of farms within the affected radius is returned and verified. **Not runtime-verified.**
- [~] **6.3 — Draft Claim Creation**
  - [x] New `pending_farmer_confirmation` status added to the claim status schema. *(`draft_claim_service.py`, `DRAFT_STATUS`)*
  - [x] Draft claims created correctly — no photo evidence, `confidence_score=0.00`, pre-filled location/incident_type/date. *(Confirmed by direct code read of `generate_draft_claims_for_event`.)*
  - [x] Dashboard exclusion — **BUG FOUND AND FIXED.** `app/api/reports.py`'s `GET /api/reports` had NO status filter at all — drafts would have leaked straight into the Official Dashboard, contrary to the developer's earlier sign-off. Also found the same missing filter in `/geo-summary` (main query + two subqueries), which would have let drafts skew the GIS map's cluster stats. Fixed all four spots; see `reports.py` diff.
  - [x] Done when: a draft claim exists with correct status and does not appear on the Official Dashboard. *(Code-verified after fix — still needs a live runtime check to fully close out, since a live DB was never available in this conversation.)*
- [~] **6.4 — Farmer Notification & Confirmation Flow**
  - [x] "Pending Confirmation" section added to Farmer PWA's "My Claims" view. *(`frontend/src/app/farmer/claims/page.tsx`, splits on `status === "pending_farmer_confirmation"`)*
  - [ ] Existing GPS+photo submission flow wired to accept a draft claim ID and convert it to a real `submitted` claim on completion. **Not confirmed by audit — needs explicit check.**
  - [ ] Done when: a test draft claim appears in the farmer's UI and converts correctly to `submitted` after GPS+photo completion, then appears on the Official Dashboard. **Not runtime-verified.**

---

## Phase 7: PMFBY Handoff & Village Pradhan Notification
- [~] Add village/local-admin unit and Pradhan contact data to schema.
- [~] Build Verification Certificate generator (structured JSON/PDF).
- [~] Create endpoint for official certificate export.
- [~] Build PMFBY batch compilation data export service.
- [~] Implement Pradhan notification record generation upon batch verification.
- [~] **7.1 — Schema: Village & Pradhan Contact Data**
  - [x] `village_contacts` table (or equivalent fields): village name, district, Pradhan name, Pradhan contact info. *(`backend/app/db/init_db.py`, seeded with 3 dummy records e.g. "Ram Singh", "Demo Village")*
  - [ ] Done when: the table exists, is populated, and a report correctly joins to its village's Pradhan contact. **Not runtime-verified — join query not actually run.**
- [~] **7.2 — Verification Certificate Generation**
  - [x] `GET /api/reports/{report_id}/certificate` endpoint active. *(`backend/app/api/reports.py`)*
  - [x] PDF generation via ReportLab, embeds farmer details, AI breakdown, weather. *(`backend/app/services/certificate_service.py`)*
  - [ ] Done when: verifying a test claim produces a real certificate with real data, retrievable via the endpoint. **Not runtime-verified — no PDF output inspected yet.**
- [~] **7.3 — Batch Compilation for PMFBY Handoff**
  - [x] Re-confirmed by direct code read of `pmfby_export_service.py::compile_pmfby_batch`: correct status filter (`verified`/`auto_approved`), correct state/district/date-range scoping, real dedup via `case_history` remarks check, no payment/disbursement logic present. Also creates `PradhanNotification` rows aggregated per village in the same commit (covers 7.4's core logic too).
  - [ ] Done when: a test batch compilation produces a correct dataset of verified claims. **Not runtime-verified — logic reads correctly but has not been executed against a live DB.**
- [~] **7.4 — Pradhan Notification Record**
  - [x] `PradhanNotification` model created; `compile_pmfby_batch` in `backend/app/services/pmfby_export_service.py` aggregates claims by village and inserts notification records.
  - [ ] Done when: a test batch compilation produces a correctly-associated Pradhan notification record. **Not runtime-verified — no DB row actually inspected.**

*(Note: AI auto-judgment thresholds established in Phase 2—auto-approve ≥80-85%, auto-reject ≤30-40%—continue to govern claim routing and do not require duplication.)*

---

## Phase 8: Offline-First Synchronization
**IMPORTANT CORRECTION:** the sub-phase breakdown below was originally written and built (`lib/offline/db.ts`, `sw.js`, `registerSW.ts`, `syncEngine.ts`, `useOfflineClaimSubmit.ts`, `SyncStatusPanel.tsx`) without knowing a simpler offline system **already existed** in the codebase (`frontend/src/lib/db.ts` + the offline logic inline in `frontend/src/app/farmer/page.tsx`). That earlier work is **not wired into the app** and should be treated as parked/unused — a possible future upgrade path, not the current implementation. What's actually live is documented below.

- [x] **8.1/8.2 — Pre-existing offline storage (already in the codebase, not built this phase)**
  - [x] `frontend/src/lib/db.ts` — `idb`-based `offline-reports` store. Simpler than a service-worker approach: no app-shell caching, no Background Sync API — relies on the page being open and a plain `online` event listener.
  - [x] `frontend/src/app/farmer/page.tsx` — 3-step submission wizard with online/offline branching in `handleSubmit`, a "queued" count badge, and `syncOfflineReports()` on reconnect.
- [x] **8.3 — draft_id support added (this session's actual fix)**
  - [x] `db.ts`: added `draft_id?: string | null` to the `OfflineReport` schema, replaced `any` param type with the proper interface.
  - [x] `farmer/page.tsx`: reads `draft_id` from the URL via `useSearchParams`, threads it through the online-submit `FormData`, the offline `saveOfflineReport` call, and — critically — the `syncOfflineReports` reconnect loop (would otherwise have silently dropped it on sync even if captured correctly at submit time). Added a small banner so the farmer knows they're confirming a draft, not filing fresh.
  - [x] Done when: a draft claim's GPS+photo confirmation correctly reaches the backend with `draft_id` attached, whether submitted online or synced later from offline. **Code-verified (type-checked, diffed for unintended changes); not yet runtime-tested.**
- [x] **Broken link fixed**
  - [x] `claims/page.tsx`'s `DraftClaimCard` linked to `/farmer/submit?draft_id=...` — that route never existed anywhere in the app (confirmed via full route-tree listing). Fixed to `/farmer?draft_id=...`, the actual wizard's real location.
- [ ] **Known gaps in the live system (not blocking, but real — worth a future pass)**
  - [ ] No service worker / app-shell caching — first-ever load with zero connectivity may fail before the offline-submit logic can even run.
  - [ ] No Background Sync API — sync only fires while the tab is open and catches a browser `online` event; closing the tab mid-reconnect means no sync until reopened.
  - [ ] No retry/backoff distinction — a permanently-failing sync (e.g. a real validation error) would retry silently forever on every reconnect rather than surfacing to the farmer.
  - [ ] No per-claim failure visibility — only a total "queued" count, no way to see *why* a specific claim hasn't synced.
- [ ] **Parked (built, verified, NOT integrated — available if the gaps above are ever prioritized)**
  - Files: `lib/offline/db.ts`, `lib/offline/registerSW.ts`, `lib/offline/syncEngine.ts`, `lib/offline/useOfflineClaimSubmit.ts`, `components/OfflineProvider.tsx`, `components/SyncStatusPanel.tsx`, `public/sw.js`.
  - These implement service-worker caching, real Background Sync, retry/backoff, and a full sync-status UI — everything in the gap list above. Not deleted, just not currently referenced by any live page.

---

## Phase 9: Multispectral Evidence & Drone AI Cross-Reference
*(Split out from the original Phase 8, which bundled offline-first sync with drone/NDVI work — the user chose offline-first as the priority; this becomes the next phase after 8 is complete.)*
- [ ] **9.1 — Multispectral Evidence Schema**
  - [ ] Add `drone_image_url` and `ndvi_score` fields to the `evidence` and `loss_reports` schema.
  - [ ] Done when: Database and API accept drone metadata as a valid upload type.
- [ ] **9.2 — AI Cross-Reference Upgrade**
  - [ ] Update the AI auto-judgment pipeline to factor in NDVI scores and validate ground photos against overhead drone imagery.
  - [ ] Done when: The confidence score successfully recalculates using combined smartphone + drone data.
