[Deploy on one server with Docker and HTTPS](DEPLOY.md)

<div align="center">

  # 🌾 FasalRakshak (फसल रक्षक)
  ### **AI-Powered Crop Loss Evidence & Verification System**

  <p align="center">
    <strong>Smart India Hackathon (SIH) 2026 Baseline Architecture</strong>
  </p>

  <!-- Badges -->
  <p align="center">
    <a href="https://sih.gov.in"><img src="https://img.shields.io/badge/SIH-2026-emerald?style=for-the-badge&logo=gov.in&logoColor=white" alt="SIH 2026" /></a>
    <a href="https://python.org"><img src="https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12" /></a>
    <a href="https://fastapi.tiangolo.com"><img src="https://img.shields.io/badge/FastAPI-0.110-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" /></a>
    <a href="https://nextjs.org"><img src="https://img.shields.io/badge/Next.js-14-000000?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js" /></a>
    <a href="https://postgresql.org"><img src="https://img.shields.io/badge/PostgreSQL-16%20%2B%20PostGIS-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL" /></a>
    <a href="https://pytorch.org"><img src="https://img.shields.io/badge/PyTorch-Vision-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white" alt="PyTorch" /></a>
  </p>

  <p align="center">
    <a href="#-the-problem">Problem</a> •
    <a href="#-the-solution">Solution</a> •
    <a href="#-architecture--tech-stack">Architecture</a> •
    <a href="#-pre-coding-documentation-navigation">Documentation Map</a> •
    <a href="#-license">License</a>
  </p>

  ---
</div>

## 📌 Executive Summary

**FasalRakshak** is an AI-powered crop loss evidence collection, meteorological correlation, and claim verification platform.

It addresses the critical operational gap between smallholder farmers reporting crop damage under insurance programs (such as PMFBY) and insurance claim inspectors tasked with verifying loss claims accurately.

Rather than replacing government or insurance infrastructure, **FasalRakshak acts as an intelligent evidence verification layer** that accelerates genuine claim processing while filtering out fraudulent, duplicated, or mislocated submissions.

---

## ⚡ The Problem

| Pain Point | Current Challenge | FasalRakshak Solution |
| :--- | :--- | :--- |
| **Delayed Approvals** | Traditional manual field inspections take weeks/months. | Automated AI evidence confidence score generated in seconds. |
| **Evidence Tampering** | Reused photos, altered timestamps, and fake GPS tags. | OpenCV blur detection + `pHash` perceptual duplicate search + EXIF audit. |
| **Single-Photo Bias** | Claims decided solely on isolated photos without context. | Multi-modal correlation combining weather events, location, and crop CV models. |

---

## 🚀 Key Pillars & Features

- 📸 **Guided Geotagged Capture (Farmer PWA)**: Captures loss photos along with verified device metadata (GPS latitude/longitude, timestamp) with offline queueing support.
- 🔬 **Computer Vision Loss Assessment**: MobileNet/ResNet models evaluate crop type, damage pattern (inundation, lodging, scorching, pest infestation), and loss severity percentage.
- 🛡️ **Perceptual Image Duplicate Audit**: 64-bit `pHash` perceptual hashing detects identical or similar photos resubmitted across different farms or dates.
- 🌤️ **Geospatial Weather Correlation**: Cross-references reported loss time/location with localized meteorological data (rainfall, storm, hail, temperature) using the Open-Meteo API.
- 📊 **Official Verification Workspace**: Inspector GIS dashboard with unified score breakdowns (Quality + Vision + Weather + Integrity Audit) to approve, reject, or request field audits in one click.

---

## 🏗️ Architecture & Tech Stack

```
[ Farmer Mobile PWA ] <---> [ FastAPI REST API ] <---> [ PostgreSQL / PostGIS ]
                                   |                         | (pgvector)
[ Official Dashboard ] <----------+                         +---> [ MinIO / S3 ]
                                   |
                           [ Redis Streams ]
                                   |
                  +----------------+----------------+
                  |                                 |
         [ AI Vision Worker ]             [ Weather & Anomaly Worker ]
         (PyTorch / OpenCV)               (Open-Meteo / Rules Engine)
```

<div align="center">

| Component | Technology | Role |
| :--- | :--- | :--- |
| **Frontend** | `Next.js 14` `TypeScript` `Tailwind CSS` | Unified Web App (Farmer PWA + Inspector Dashboard) |
| **Backend API** | `Python 3.12` `FastAPI` `SQLAlchemy` | Async REST endpoints, presigned S3 URLs, auth |
| **Database** | `PostgreSQL 16` `PostGIS 3.4` `pgvector` | Spatial geometries & perceptual hash similarity |
| **Queue & Broker** | `Redis 7 Streams` | Event bus for background AI inference workers |
| **AI / Vision** | `PyTorch` `OpenCV` `ImageHash` | Image quality, crop classification, duplicate audit |

</div>

---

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
