# FasalRakshak delivery plan

**Approved · local MVP verified · ₹0 initial budget**

Target a working MVP by **12 January 2027**, assuming prompt approval and access to local infrastructure. Use the same workflow for interview demonstrations and a supervised pilot. Training a new classifier is outside the two-week critical path. A real pilot has additional pilot safeguards.

**Demo acceptance test.** An administrator provisions an official. A farmer signs in, captures a photo with location, submits offline and reconnects. Exactly one report appears in the farmer's history and on the official's map. The official sees evidence checks, records a decision and explains it. The farmer downloads a certificate for an approved claim. Repeat online and test rejection. Use permitted real photos and accurate observations. Show unavailable checks explicitly.

## Working agreement

After approval, inspect Git status and divergence first. The audit found extensive uncommitted work on main, one commit behind the local origin/main reference. Create a new branch from the current checkout without pulling, resetting or discarding changes. Review overlapping edits before staging individual hunks. Keep secrets, caches and unrelated work out of commits.

Work in the order below, one task at a time. Implement, run, test, review the staged diff, commit, then tick the task and record the commit and verification outcome. Explain each change and its purpose in interview-friendly terms. Investigate failures and report any blocked or automatically skipped tests. A blocked check stays open. Ask before any installation, deletion, push, paid service, stack change, rewrite or large dependency. The owner deploys. Preserve working features.

Baseline 11c13cc on feature/mvp-readiness from 23d69b0. Original counts reproduced. Python 3.14.6 and Node 24.14.0.

## P0 · Days 1–4 · Safe startup and access

- [x] **01. Establish the baseline.** Check status, branch and dependency versions. Reproduce pytest, TypeScript and lint results. Verify the branch contains the existing work and record any change from 6 passed, 2 skipped, 1 collection error, 2 type errors and 14 lint errors with 5 warnings.
- [x] **02. Prevent unintended side effects.** Default SMS and demo seeding to off. Isolate the destructive spatial schema script from normal test runs. Verify a clean startup creates no demo accounts, sends no SMS and leaves existing data intact.
- [x] **03. Secure configuration.** Replace embedded service passwords with environment settings, require a private signing key and restrict exposed service ports. Verify startup rejects missing required secrets, local services remain reachable and no secret values enter Git or logs.
- [x] **04. Restore the test environment.** Locate Docker and Compose, reconcile Python dependency lists and declare the missing fakeredis test dependency. Request installation approval where needed. Verify Docker Compose configuration, pip check and all eight rate-limiter tests.
- [x] **05. Verify schema creation.** Start isolated PostgreSQL, Redis and MinIO instances with separate test storage. Reconcile Alembic and startup table creation. Verify PostGIS and vector, upgrade a fresh database to head twice, then check a representative existing schema on a backup copy.
- [x] **06. Separate health and readiness.** Keep liveness available when Redis fails and preserve rate limits on protected routes. Verify liveness returns 200, readiness reports unavailable dependencies and recovers when all three services return.
- [x] **07. Fix sign-in.** Correct both three-argument login calls, remove public official registration and restrict redirects to valid local destinations. Verify TypeScript passes, correct credentials work, wrong credentials fail and public sign-up creates only farmers.
- [x] **08. Verify roles.** Update integration tests to provision officials through an administrator. Verify a farmer cannot review reports, an official cannot provision admins and an admin can create an official.
- [x] **09. Complete session handling.** Connect refresh and logout, handle expired sessions and validate registration inputs. Verify renewal, revocation, failed refresh and account switching without losing unsent claims.
- [x] **10. Require human decisions.** Exclude the random classifier from processing, scores, explanations and certificates. Disable automatic claim decisions. Verify processing needs no model download and only an authorized reviewer can approve or reject, even at extreme scores.

## P1 · Days 5–10 · Complete the claim workflow

- [x] **11. Verify uploads.** Exercise the production endpoint with authorized photos, invalid files, oversize uploads, missing GPS and EXIF discrepancies. Verify valid evidence is private, invalid input creates no claim and location discrepancies are visible to reviewers.
- [x] **12. Make retries safe.** Persist a per-farmer submission ID across online and offline retries. Verify a timeout followed by replay creates one claim and one evidence record, including concurrent requests.
- [x] **13. Recover interrupted processing.** Make committed reports recoverable when Redis publication fails. Verify a worker restart and repeated delivery produce one completed assessment without losing the report.
- [x] **14. Protect shared devices.** Scope queued photos and claims to their owner. Keep private API responses and evidence out of shared service-worker caches. Isolate legacy records with unknown ownership. Verify a second account cannot view or upload the first account's evidence offline or online.
- [x] **15. Verify offline recovery.** Show pending, failed and retry states. Capture offline, reload, reconnect and test an expired login. Verify successful sync after the owner signs back in and a single history entry.
- [x] **16. Explain evidence checks.** Show blur, duplicate, EXIF and actual weather results separately. Verify repeat-image detection, weather date and location matching, and an explicit unavailable state during an outage.
- [x] **17. Complete official review.** Verify the list, GIS clusters, evidence links, remarks and status history against stored reports. Confirm rejected claims show the reason and unauthorized status changes fail.
- [x] **18. Verify certificates.** Check PDF contents against the approved report. Confirm another farmer and an unapproved claim cannot obtain a certificate. Clearly identify the issuer and avoid implying insurer authorization.
- [x] **19. Align exports.** Reconcile the dashboard batch request with backend report export, preserving their distinct formats and permissions. Verify authorized filters and row counts, deny unauthorized access and label unsupported handoffs clearly.
- [x] **20. Refine the existing green mobile interface.** Cover English and Hindi for the core journey, including errors and sync messages. Verify at 360 px and desktop widths, with keyboard navigation and denied camera or location permissions.

## P1 · Days 11–14 · Release checks and handoff

- [x] **21. Configure deployment URLs.** Use a shared API base for the client and both upload paths. Configure allowed origins and public signed evidence URLs. Verify a non-local HTTPS origin works, unknown origins fail and browser requests contain no hardcoded localhost destination.
- [x] **22. Resolve lint and build failures.** Run npm run lint, TypeScript with no emit and npm run build from frontend. Verify a fresh production start serves login, registration, farmer history and dashboard routes.
- [x] **23. Run regression checks.** Run the complete configured pytest suite with services available, review standalone scripts before isolated execution, and exercise the demo acceptance test on mobile and desktop. Record failures, skips, commands and results. Verify no unexplained skips or failing checks remain.
- [x] **24. Prepare deployment documentation.** Correct the existing .env.example, document frontend and backend variable names, required values, secret handling and disabled features. Update README versions, exact tested commands, troubleshooting, backup, restore and rollback. Verify setup from a clean checkout without private files.
- [x] **25. Rehearse the release.** Run the local deployment sequence below. Record memory and storage needs, compare with free hosting, and prepare an interview walkthrough. Verify a restart preserves reports, private images and queued jobs. Record cloud checks separately until the owner deploys.

If infrastructure delays threaten the target, flag the schedule risk early. Keep privacy, human review and the full claim workflow mandatory. Discuss scope changes before moving any MVP item.

## Deployment sequence for the owner

These are planned steps. Task 24 will supply commands verified against the finished code. No cloud resources have been provisioned.

1. **Choose a target.** Check the free options below first. Use local Docker if capacity, architecture, HTTPS, durable storage or budget checks fail. Avoid trial-only allowances and automatic billing.
2. **Prepare configuration.** Set unique database, MinIO and application secrets outside Git. Set API, frontend, storage and weather endpoints, allowed origins and token lifetimes. Keep demo seeding, untrained inference and SMS disabled.
3. **Start infrastructure.** From backend validate Compose, build the PostGIS image and start PostgreSQL, Redis and MinIO with persistent volumes. Keep data services private. Verify health and private bucket access.
4. **Prepare the database.** Back up existing data and evidence, verify restoration on an isolated copy, run Alembic to head and bootstrap the first administrator interactively.
5. **Launch the backend.** Start one API instance with the existing in-process workers. Confirm readiness and stream consumption. For cloud use, configure HTTPS for the API and signed evidence access without exposing the storage console.
6. **Launch the frontend.** Set its API address before building. Run the production build locally or configure the frontend project root on the eligible host. Verify CORS, TLS, camera, GPS, service worker and signed images from the actual browser origin.
7. **Smoke-test and recover.** Repeat the acceptance test, inspect errors and verify persistence. On failure pause new submissions, preserve new records, revert to the last compatible release and use the tested recovery procedure if schema rollback is needed.

### ₹0 hosting assessment

| Option | Decision and verification |
| --- | --- |
| [Vercel Hobby](https://vercel.com/docs/plans/hobby) | Candidate for a personal portfolio frontend. Check [usage terms](https://vercel.com/legal/terms) before pilot use. Requires a separately reachable HTTPS API. |
| [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) | Candidate for the backend and persistent services on one VM. Verify regional capacity, free allocation, Arm support for the current PostGIS image and Python packages, backups and idle reclamation risk. |
| [Render Free](https://render.com/docs/free) | Unsuitable for dependable background processing. Idle web services sleep, files are ephemeral and free Key Value lacks disk persistence. |
| Local Docker fallback | Run the existing infrastructure in Compose with the API and Next.js on the host. Verify on localhost or trusted HTTPS for a separate phone. Keep a working local demo even if the cloud is unavailable. |

## Pilot readiness and later scope

- [ ] **26. Pilot safeguards.** Before accepting real participant data, agree on consent, access, retention, recovery, support and disputed decisions with the pilot organizer. Verify a supervised walkthrough, cross-account isolation and restoration of database and evidence together.
- [ ] **27. Train a crop-damage classifier.** Confirm dataset rights and labels, separate farms across train and evaluation sets, train within approved resources and version the checkpoint. Report held-out per-class metrics, confusion matrix and limits before enabling advisory predictions. Retain human review.
- [x] **28. Confirm weather drafts.** Connect weather-event matching to farmer confirmation. Verify correct farm ownership, one draft per event and no duplicate report on confirmation.
- [ ] **29. Validate drone analysis.** Distinguish RGB proxies from genuine multispectral measurements throughout storage, review and exports. Verify known imagery and missing-band behavior.
- [x] **30. Validate village alerts.** Check opt-in, recipient selection, retry limits and duplicate suppression without sending SMS. Require explicit paid-service and sending permission before any live test.
- [ ] **31. Complete advanced PMFBY handoff.** Confirm the recipient's required format and authorization. Validate the exported file against that specification before any external transfer.

## Verification log

- 02 / 4795dfc. Startup left zero farmers and contacts in the fresh database. Disabled dispatch returned without touching the queue.
- 03 / ce9ae3b. Compose services healthy on loopback with generated test credentials. A short production signing key was rejected.
- 04 / ba8cf35. Docker Desktop 29.7.2 and Compose 5.3.1 found. pip check and 14 unit tests passed.
- 05 / b135009. Alembic reached head twice and on a clone of the isolated test database. The original user database was left alone. Test a legacy backup separately before any upgrade.
- 06 / b736cc1. Healthy GET / and /ready returned 200. Unreachable Redis produced 200 and 503 respectively and 503 on protected requests.
- 07 / d23dcbe and 08 / 2d23247. TypeScript and sign-in lint passed. Real API integration passed for sign-in, invalid password, administrator provisioning and forbidden role checks.

- 09 / a87300f. Verified login, refresh rotation, rejection of old tokens and logout. Access JWTs remain in browser local storage. Long-lived renewal is tab-scoped.
- 10 / f6500f2. Removed random predictions and automatic decisions. Real photos entered human review and both outcome paths passed.
- 11–13 / c0bf1d8. Invalid and oversized multipart uploads rejected, concurrent replay produced one report and one evidence record, and redelivery did not duplicate evidence. When a real Redis connection failed after commit, the dispatch record survived and a new consumer produced one evidence row. A known EXIF mismatch fixture is outstanding.
- 14–15 / 1bd224a. Owner-scoped IndexedDB and restricted service-worker caching implemented. Legacy entries without owner IDs stay isolated.
- 16. Real Open-Meteo request for the fixed Ludhiana test returned 13.4 mm on 15 July 2025. Network-disabled runs kept absent data unavailable. Preserve this distinction in demonstrations.
- 17–19 / c0bf1d8. Tested GIS HTTP response, history, PDF restrictions, CSV and XLSX downloads, rejection of official batch requests and deduplicated admin batches. Further visual PDF and map checks are useful.
- 20 / 3ca6cb7. Hindi controls cover the main farmer steps and selected review actions. Additional localization and device tests remain.
- 21–22 / 7b4aed2 and 3ca6cb7. Non-local CORS preflight allowed only configured origins. Next production build generated nine pages, TypeScript and strict lint passed. Six app routes, service worker and readiness returned HTTP 200 locally. Public TLS, signed storage host and provider limits need owner verification on deployment.
- 23. The isolated local demo runner passed 19 pytest tests without skips. Browser verification and deployment rehearsal are tracked separately.

### Local release checks

- 71bd264 removed the assumed one-acre measurement. Newly reported farms without measurements retain a null value, and the PDF says ?Not provided?. Historical user records were untouched. Indian incident dates are used for weather queries.
- 884a382 provides the local runner, environment templates and operator instructions. A clean Git archive passed all 19 tests using the existing virtual environment and isolated services. Alembic upgraded a fresh database through 003_optional_area, and a second upgrade did nothing. Environment interpolation was verified without storing secrets in Git.
- Headless Edge at 360 px rendered sign-in and farmer capture with no horizontal overflow. The Hindi control changed the document language. A permitted local photo was queued directly in IndexedDB, remained hidden on a different account and synced once on return to the original farmer. This checks the queue independently of device camera access.
- Both approved demo photos lack GPS EXIF. The application recorded missing GPS. A separate GPS fixture was checked below.
- Keep the public pilot closed until the pilot safeguards are agreed and field-tested. No automatic decisions, external handoff, live SMS or paid services were used.

- Offline reload passed in Edge. The queued upload remained private across account changes, recovered once online and produced exactly one claim. The desktop landing page fit at 1366 px. Physical camera and GPS permission behavior still needs a phone check.
- Restarted only the fasalmvp Compose project. All three services became healthy. Counts before and after were 22 reports, 22 evidence rows and 22 Redis stream entries. The latest MinIO photo remained readable at 63,380 bytes. No classifier assessments were created.
- Interview walkthrough: sign in as a farmer, show the local queue, switch to the official profile, explain the quality and duplicate flags, record a decision, then open the farmer history and verified PDF. Explain that the submission key prevents duplicate claims and the database retains unfinished processing work across broker failures.

### Latest verification, 29–30 December 2026

- 6f6b3b9 exercised a [GPS-tagged JPEG](https://github.com/ianare/exif-samples/tree/master/jpg/gps) with the same coordinates and then 5,693.511 km away. The official saw the critical mismatch. The unsigned fetch returned 403 and the signed download matched the file. Private evidence, oversized and invalid input, and missing GPS were checked separately.
- fe07210 processed one regional event from the [Ludhiana archive](https://archive-api.open-meteo.com/v1/archive?latitude=30.901&longitude=75.8573&start_date=2025-06-01&end_date=2025-09-30&daily=rain_sum,temperature_2m_max,wind_speed_10m_max&timezone=auto). The test used the 75.6 mm daily rainfall reading on 3 September 2025. The draft stayed out of review and GIS until confirmed. Another farmer received 404, the same retry returned the original ID, a new submission key received 409 and GIS counted each claim once.
- 09330e8 checked opt-in, disabled dispatch, uniqueness per batch and contact, retry limits and suppression after uncertain delivery. No SMS was sent.
- 20ae712 used the second permitted RGB photo as input for the optional image path in an isolated weather database. Review, CSV and Excel agreed on VARI. A grayscale copy was rejected and NDVI remained null. Task 29 stays open for a real multispectral sample.
- 6803595 ran both standalone database checks on the isolated stack. The spatial diagnostic now checks a specific farm inside and outside the radius without inserting a weather event. The two shell scripts assume a live target and temporary files. Their cases were exercised directly through pytest against the isolated API, including identifier-specific lockout and the description length limit. The shell scripts themselves were reviewed only.
- The [dataset audit](DATASET_AUDIT.md) covers license and label suitability only, per owner instruction. Tasks 26, 27, 29 and 31 await organizer requirements, training scope, imagery and the official template respectively.
- 5aaf718 and 5c60edd passed TypeScript, ESLint with zero warnings and the production Next.js build. Edge passed at 360 and 1366 px. It exercised Hindi switching, keyboard focus, denied camera with a gallery fallback, GPS refusal, offline reload, owner isolation and one sync. The reviewer searched by claim ID, selected by keyboard and approved the test record at mobile width. The farmer expanded history and downloaded a PDF with a valid file signature. Initial browser checks needed the correct permission context and expanded details. Physical device sensors and a native photo picker still need a phone rehearsal.
- Ran the README test command on migration 006_rgb_vari. All 21 configured tests passed in 48.86 seconds, with no skips. The stack also passed fresh migration, readiness and the prior restart check. See README for measured memory and storage, free hosting conditions and the owner deployment sequence. Local results do not establish public reachability, a tested cloud restore or pilot readiness.
