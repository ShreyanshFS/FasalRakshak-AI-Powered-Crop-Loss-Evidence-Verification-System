# IMPLEMENTATION ROADMAP & DEVELOPMENT TASKS

## Phase 1: Core Foundation & Pre-Coding (Completed)
- [x] Analyze `IMP Doc` Foundation, Blueprint, and Pre-coding requirements.
- [x] Decide architecture: Unified Web Application (Responsive Farmer PWA + Official Desktop Dashboard).
- [x] Create project foundation docs: [`PROJECT_VISION.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/PROJECT_VISION.md), [`ARCHITECTURE.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/ARCHITECTURE.md), [`DATABASE_DESIGN.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/DATABASE_DESIGN.md), [`REQUIREMENTS.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/REQUIREMENTS.md), [`CONSTRAINTS.md`](file:///C:/Users/Lenovo/Programming/Projects/FasalRakshak-AI-Powered-Crop-Loss-Evidence-Verification-System/CONSTRAINTS.md).

---

## Phase 2: Backend API & AI Engine
- [x] Initialize Python FastAPI project structure (`app/`, `api/`, `models/`, `services/`, `workers/`).
- [x] Set up PostgreSQL DB connection & SQLAlchemy async models.
- [x] Implement Authentication & User management (Farmer / Official roles).
- [x] Build Computer Vision Pipeline (Crop classification, damage percentage, blur/quality score, pHash generation).
- [x] Build Weather Correlation Service (Open-Meteo API integration).
- [x] Build Anomaly & Fraud Detection Engine (Duplicate image search, location validation).
- [x] Implement AI Auto-Judgment Engine (auto-approving/rejecting extreme confidence claims).

---

## Phase 3: Unified Web Application (Frontend)
- [x] Initialize Next.js 14 Web Application with TypeScript & Tailwind CSS.
- [x] Create shared design system & high-contrast, premium dark UI theme.
- [x] Implement **Farmer Mobile View (PWA)**:
  - [x] Farm selector & loss report wizard.
  - [x] Guided camera capture with live GPS geotagging.
  - [x] Offline queue management with IndexedDB / Service Workers.
  - [x] Case status timeline.
- [x] Implement **Official Verification Dashboard**:
  - [x] Interactive Map view (MapLibre GL JS) showing regional claim heatmaps.
  - [x] Evidence Intelligence drawer (Quality, CV output, Weather chart, Fraud flags).
  - [x] Status transition modal (Approve / Reject / Request Inspection) with audit log.

---

## Phase 4: Integration, Verification & SIH Demo Prep
- [ ] End-to-end integration test (Farmer report submission -> AI processing -> Official review workflow).
- [ ] Generate realistic sample data (farms, weather events, crop damage images).
- [ ] Final SIH pitch walkthrough & live verification test.

---

## Phase 5: Secure Identity & Access Hardening
- [ ] Rebuild auth as a proper database-backed, role-separated identity system.
- [ ] Restrict Official (HQ) accounts to admin-created or invite-gated only (not self-registerable via public endpoint; Farmer accounts remain self-registerable).
- [ ] Implement password hashing via Argon2/bcrypt.
- [ ] Implement short-lived access tokens + refresh tokens, with JWT secret from `.env` only.
- [ ] Implement token revocation on logout.
- [ ] Add Redis-backed rate limiting on `/auth/login` and `/auth/register`.
- [ ] Perform full input validation and SQL-injection audit across all endpoints.
- [ ] Harden file upload validation (type, size, content).
- [ ] Restrict CORS to explicit allowed origins.
- [ ] Extend `case_history` audit pattern to log auth events (logins, failed attempts, role changes).
- [ ] **5.1 — Password & Token Foundations**
  - [ ] Argon2/bcrypt password hashing on register/login.
  - [ ] Short-lived access tokens (15-30 min) + refresh token issuance and refresh endpoint.
  - [ ] JWT secret loaded from `.env`, never hardcoded.
  - [ ] Done when: register → login → refresh token cycle works end-to-end, verified with real requests.
- [ ] **5.2 — Role Separation & Admin-Gated Official Accounts**
  - [ ] Public `/auth/register` locked to farmer role only.
  - [ ] Admin-only endpoint or invite-code mechanism for creating official accounts.
  - [ ] Server-side role checks as middleware/dependency on all official-only routes.
  - [ ] Done when: public registration as "official" is rejected; an admin-created official account can log in and access official-only routes.
- [ ] **5.3 — Brute-Force Protection & Token Revocation**
  - [ ] Redis-backed rate limiting on `/auth/login` and `/auth/register`.
  - [ ] Logout with token revocation (blocklist or equivalent).
  - [ ] Done when: rapid repeated login attempts get rate-limited; a logged-out token is rejected on next use.
- [ ] **5.4 — Input/Injection/Upload Hardening Audit**
  - [ ] Audit every endpoint for Pydantic validation coverage.
  - [ ] Confirm no raw SQL string interpolation anywhere.
  - [ ] Confirm file upload validation (type/size/content).
  - [ ] CORS restricted to explicit allowed origins.
  - [ ] Done when: a full endpoint validation report is produced and any gap found is fixed and re-verified.
- [ ] **5.5 — Auth Audit Logging**
  - [ ] Extend `case_history` pattern (or add a parallel `auth_audit_log`) for login successes, failures, and role changes.
  - [ ] Done when: failed and successful logins both produce real, queryable log entries.

---

## Phase 6: Proactive Weather-Triggered Claim Drafting
- [ ] Create scheduled/background job monitoring Open-Meteo for severe weather events across regions with registered farms.
- [ ] Define and document thresholds for what counts as a triggering event.
- [ ] Implement PostGIS spatial query to identify farms within the affected area when a severe event is detected.
- [ ] Add new claim status: `pending_farmer_confirmation` — a draft claim pre-filled with farm location/likely incident type/date.
- [ ] Implement in-app farmer notification of a pending draft claim requiring their confirmation.
- [ ] Ensure farmers complete the existing GPS-verification + photo-upload flow to convert a draft into a `submitted` claim (no auto-conversion).
- [ ] **6.1 — Weather Monitoring Job (Detection Only)**
  - [ ] Scheduled/background job polling Open-Meteo for severe weather signals across regions with registered farms.
  - [ ] Defined, documented thresholds for a triggering event.
  - [ ] No claim creation yet — detection and logging only.
  - [ ] Done when: the job correctly detects and logs a real severe-weather event using live Open-Meteo data.
- [ ] **6.2 — Affected-Area Farm Matching**
  - [ ] PostGIS spatial query to find farms within a detected event's affected radius.
  - [ ] Still no claim creation — matching and logging only.
  - [ ] Done when: given a test event, the correct set of farms within the affected radius is returned and verified.
- [ ] **6.3 — Draft Claim Creation**
  - [ ] New `pending_farmer_confirmation` status added to the claim status schema.
  - [ ] Draft claims created for matched farms — no photo evidence, pre-filled with location/likely incident type/date.
  - [ ] Draft claims explicitly excluded from all official-facing dashboard queries.
  - [ ] Done when: a draft claim exists with correct status and does not appear on the Official Dashboard.
- [ ] **6.4 — Farmer Notification & Confirmation Flow**
  - [ ] "Pending Confirmation" section added to Farmer PWA's "My Claims" view.
  - [ ] Existing GPS+photo submission flow wired to accept a draft claim ID and convert it to a real `submitted` claim on completion.
  - [ ] Done when: a test draft claim appears in the farmer's UI and converts correctly to `submitted` after GPS+photo completion, then appears on the Official Dashboard.

---

## Phase 7: PMFBY Handoff & Village Pradhan Notification
- [x] Add village/local-administrative-unit and Pradhan (village head) contact data to the schema if not already present.
- [x] Generate a "Verification Certificate" (structured JSON, optionally PDF) on official claim verification, detailing claim ID, farmer details, crop/incident type, AI confidence breakdown, evidence reference, weather correlation summary, official's decision/remarks, and timestamp.
- [x] Create endpoint for an official to export/download a verification certificate for a claim.
- [x] Build batch compilation mechanism for newly-verified claims, structured for PMFBY office handoff (data export only, no payment action).
- [x] Generate Pradhan notification record when a farmer's claim is added to a verified batch, enabling the Pradhan to flag missing farmers.
- [x] **7.1 — Schema: Village & Pradhan Contact Data**
  - [x] `village_contacts` table (or equivalent fields): village name, district, Pradhan name, Pradhan contact info.
  - [x] Farms/reports linked to their village.
  - [x] Seeded with realistic test data.
  - [x] Done when: the table exists, is populated, and a report correctly joins to its village's Pradhan contact.
- [x] **7.2 — Verification Certificate Generation**
  - [x] On official claim verification, generate a structured JSON record (claim ID, farmer details, crop/incident type, AI confidence breakdown, evidence reference, weather correlation, official's decision + remarks, timestamp).
  - [x] `GET /api/reports/{id}/certificate` endpoint added.
  - [x] Done when: verifying a test claim produces a real certificate with real data, retrievable via the endpoint.
- [x] **7.3 — Batch Compilation for PMFBY Handoff**
  - [x] Endpoint/job compiling newly-verified claims into a batch dataset structured for PMFBY office handoff — data export only, no payment/disbursement logic.
  - [x] Done when: a test batch compilation produces a correct dataset of verified claims.
- [x] **7.4 — Pradhan Notification Record**
  - [x] Notification record generated and associated with the correct village's Pradhan when a farmer's claim is added to a verified batch — in-app/DB record only, no real SMS/email integration in this phase.
  - [x] Done when: a test batch compilation produces a correctly-associated Pradhan notification record.

---

> **Note on AI Auto-Judgment:** The auto-judgment thresholds (auto-approve ≥80-85% confidence with no anomaly flags, auto-reject ≤30-40% confidence or critical anomaly flag, middle band requires human review) are an existing, intentional design decision established in Phase 2. They apply to these phases as well and do not require duplicate implementation.

---

## Phase 8: Offline-First Synchronization & Drone Image Processing
- [ ] Implement Offline Mode (IndexedDB) for Farmer PWA.
- [ ] Build Background Sync mechanism for delayed claim submissions.
- [ ] Expand Evidence schema to accept multispectral (NDVI) drone imagery.
- [ ] Upgrade AI engine to cross-reference drone imagery with smartphone photos.
- [ ] **8.1 — Offline Data Storage (Farmer PWA)**
  - [ ] Configure IndexedDB to cache GPS, timestamps, and drafted claims locally when offline.
  - [ ] Done when: A farmer can fill out a form and capture evidence without internet access.
- [ ] **8.2 — Background Synchronization Engine**
  - [ ] Implement Service Worker sync queue to automatically push cached claims when connectivity is restored.
  - [ ] Done when: An offline claim is automatically uploaded to the backend upon network reconnection.
- [ ] **8.3 — Multispectral Evidence Schema**
  - [ ] Add `drone_image_url` and `ndvi_score` fields to the `evidence` and `loss_reports` schema.
  - [ ] Done when: Database and API accept drone metadata as a valid upload type.
- [ ] **8.4 — AI Cross-Reference Upgrade**
  - [ ] Update the AI auto-judgment pipeline to factor in NDVI scores and validate ground photos against overhead drone imagery.
  - [ ] Done when: The confidence score successfully recalculates using combined smartphone + drone data.

