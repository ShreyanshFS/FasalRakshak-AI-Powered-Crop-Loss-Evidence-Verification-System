# ARCHITECTURE SPECIFICATION: FasalRakshak

## 1. System Context & Overview
FasalRakshak is designed as a decoupled, multi-tier system that provides dual user experiences over a unified API infrastructure:

1. **Client Tier**:
   - **Farmer PWA**: Mobile-responsive Progressive Web App built for low-bandwidth environments with camera access, GPS geotagging, and offline claim queueing.
   - **Official Verification Dashboard**: Desktop GIS workstation built for insurance officials to audit loss evidence, analyze weather correlation charts, and execute claim status updates.

2. **Application & API Tier**:
   - **FastAPI REST Service**: Async Python API server handling authentication, presigned media upload URLs, claim submissions, and workflow status transitions.

3. **Background Processing & AI Worker Tier**:
   - **Redis Stream Consumers**: Asynchronous background workers consuming submission events to execute heavy operations:
     - *CV Vision Worker*: Crop identification, damage pattern classification, and severity percentage estimation.
     - *Quality & Duplicate Audit Worker*: Laplacian variance blur detection and `pHash` perceptual hashing for duplicate detection.
     - *Weather Correlation Worker*: Open-Meteo API fetching and meteorological anomaly scoring.

4. **Data & Storage Tier**:
   - **PostgreSQL 16 + PostGIS 3.4**: Core transactional store with spatial indexing (`GIST`) for farm land boundaries and claim coordinates.
   - **pgvector Extension**: Vector index for storing image perceptual embeddings to perform fast nearest-neighbor similarity audits.
   - **MinIO / AWS S3**: Object storage for original and optimized evidence images.

---

## 2. System Architecture Diagram

```
+-----------------------------------------------------------------------------------+
|                                 CLIENT LAYER                                      |
|                                                                                   |
|   +-------------------------------------+   +---------------------------------+   |
|   |         Farmer Mobile PWA           |   |   Official Verification Web     |   |
|   |  (Camera, GPS, Offline Queueing)    |   |    (Map, AI Inspector Drawer)   |   |
|   +-------------------------------------+   +---------------------------------+   |
+-----------------------------------|-----------------------------------------------+
                                    | HTTPS / REST / WebSockets
+-----------------------------------|-----------------------------------------------+
|                               APPLICATION LAYER                                   |
|                                                                                   |
|   +---------------------------------------------------------------------------+   |
|   |                     FastAPI Async REST API Server                         |   |
|   |             (Auth JWT, Submissions, Presigned URLs, Status)               |   |
|   +---------------------------------------------------------------------------+   |
+-------------------|-------------------|-------------------|-----------------------+
                    |                   |                   |
                    v                   v                   v
+-----------------------+   +-------------------+   +-------------------------------+
|   PostgreSQL + PostGIS|   |   MinIO / S3      |   |        Redis Streams          |
|  (ACID, Spatial, Vector)  |   | (Media Bucket) |   |         (Event Bus)           |
+-----------------------+   +-------------------+   +---------------+---------------+
                                                                    |
                                        +---------------------------+---------------------------+
                                        |                           |                           |
                                        v                           v                           v
                            +-----------------------+   +-----------------------+   +-----------------------+
                            |   CV Vision Worker    |   | Quality/Duplicate Wkr |   | Weather & Anomaly Wkr |
                            |  (PyTorch / OpenCV)   |   |   (Blur / pHash)      |   | (Open-Meteo Historical)|
                            +-----------------------+   +-----------------------+   +-----------------------+
```

---

## 3. Core Data Flow & Evidence Processing Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Farmer
    participant PWA as Farmer PWA
    participant API as FastAPI Backend
    participant DB as Postgres/PostGIS
    participant S3 as MinIO Object Storage
    participant Worker as AI Processing Workers
    actor Inspector as Verification Official

    Farmer->>PWA: Capture crop loss photo & geotag
    PWA->>API: Request presigned upload URL
    API-->>PWA: Return presigned MinIO S3 URL
    PWA->>S3: Upload raw image binary
    PWA->>API: Submit Loss Report (Location, Date, Image Reference)
    API->>DB: Insert loss_report record (Status: submitted)
    API->>Worker: Publish event to Redis Stream (loss_report_created)
    API-->>PWA: Return Claim Submission Receipt

    par Asynchronous AI Pipeline
        Worker->>S3: Fetch evidence image
        Worker->>Worker: Run Laplacian blur check & pHash perceptual hash
        Worker->>DB: Query pgvector for duplicate pHash within threshold
        Worker->>Worker: Run PyTorch CV model (Crop ID & Damage %)
        Worker->>Worker: Query Open-Meteo API for historical rainfall/wind
        Worker->>DB: Write ai_assessment, weather_events & anomaly_flags
        Worker->>DB: Update loss_report composite confidence_score
    end

    Inspector->>API: Fetch Inbox & View Report Detail
    API-->>Inspector: Return Report + AI Evidence Intelligence Panel
    Inspector->>API: Update Status (Approved / Rejected) with remarks
    API->>DB: Insert case_history audit record & update loss_report status
```

---

## 4. Planned Expansions (Phases 5-7)

To support advanced automation and integration, the architecture is expanding to include:
- **Identity & Access Hardening (Phase 5)**: Transitioning to a database-backed, role-separated auth system with Redis-backed rate limiting, strict CORS constraints, and robust token revocation capabilities.
- **Weather-Monitoring Background Job (Phase 6)**: A scheduled worker proactively querying Open-Meteo for severe weather events and triggering PostGIS spatial queries to automatically generate pre-filled draft claims for affected farms.
- **Certificate Generation Service (Implemented in Phase 7)**: A component to generate structured Verification Certificates (JSON/PDF) for verified claims, aggregating evidence, AI scoring, and weather correlation.
- **PMFBY Handoff & Notification Mechanism (Implemented in Phase 7)**: A batch export service compiling verified claims for official PMFBY office handoff (data export only), combined with a notification system to alert local Village Pradhans of processed batches.

*(Note: The AI auto-judgment decision engine built in Phase 2, which auto-approves claims with ≥80-85% confidence and auto-rejects those with ≤30-40% confidence or critical anomalies, remains the core autonomous routing mechanism.)*
