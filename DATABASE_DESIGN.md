# DATABASE DESIGN & SCHEMA: FasalRakshak

## 1. Entity Relationship Overview
FasalRakshak manages spatial farm geometries, farmer profiles, crop loss incidents, multi-file evidence metadata, AI vision assessments, historical weather indicators, and audit logs.

```mermaid
erDiagram
    users ||--o{ farms : owns
    farms ||--o{ crops : contains
    farms ||--o{ loss_reports : located_at
    users ||--o{ loss_reports : submits
    loss_reports ||--o{ evidence : contains
    loss_reports ||--o{ ai_assessments : evaluates
    loss_reports ||--o{ weather_events : correlates
    loss_reports ||--o{ anomaly_flags : flags
    loss_reports ||--o{ case_history : tracks
    village_contacts ||--o{ farms : includes

    users {
        uuid id PK
        string name
        string phone
        string role
        string language
        timestamptz created_at
    }

    farms {
        uuid id PK
        uuid farmer_id FK
        string farm_name
        numeric area_acres
        string village
        string district
        string state
        geometry location
        timestamptz created_at
    }

    crops {
        uuid id PK
        uuid farm_id FK
        string crop_type
        string variety
        date sowing_date
        string season
    }

    loss_reports {
        uuid id PK
        uuid farmer_id FK
        uuid farm_id FK
        uuid crop_id FK
        string incident_type
        timestamptz incident_time
        timestamptz reported_time
        text description
        geometry location
        string status
        string priority
        numeric confidence_score
        timestamptz created_at
    }

    evidence {
        uuid id PK
        uuid loss_report_id FK
        string file_url
        string evidence_type
        numeric latitude
        numeric longitude
        timestamptz captured_at
        numeric quality_score
        string perceptual_hash
        timestamptz created_at
    }

    ai_assessments {
        uuid id PK
        uuid loss_report_id FK
        string crop_prediction
        string damage_type
        numeric damage_percentage
        numeric confidence
        string model_version
        timestamptz created_at
    }

    weather_events {
        uuid id PK
        uuid loss_report_id FK
        numeric rainfall_mm
        numeric max_temperature
        numeric wind_speed_kmh
        string event_type
        numeric anomaly_score
        string source
        timestamptz timestamp
    }

    anomaly_flags {
        uuid id PK
        uuid loss_report_id FK
        string flag_type
        string severity
        text reason
        numeric score
        timestamptz created_at
    }

    case_history {
        uuid id PK
        uuid loss_report_id FK
        string old_status
        string new_status
        uuid changed_by FK
        text remarks
        timestamptz timestamp
    }

    village_contacts {
        uuid id PK
        string village
        string district
        string state
        string pradhan_name
        string pradhan_phone
        timestamptz created_at
    }
```

---

## 2. PostgreSQL DDL Statements & Indexing

```sql
-- Enable Extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "postgis";
CREATE EXTENSION IF NOT EXISTS "vector";

-- 1. Users Table
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) NOT NULL,
    phone VARCHAR(20) UNIQUE NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('farmer', 'official', 'admin')),
    language VARCHAR(10) DEFAULT 'hi',
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 2. Farms Table
CREATE TABLE farms (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    farmer_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    farm_name VARCHAR(100) NOT NULL,
    area_acres NUMERIC(6,2) NOT NULL,
    village VARCHAR(100) NOT NULL,
    district VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    location GEOMETRY(Point, 4326) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_farms_location ON farms USING GIST(location);
CREATE INDEX idx_farms_farmer ON farms(farmer_id);

-- 3. Crops Table
CREATE TABLE crops (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    farm_id UUID NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    crop_type VARCHAR(50) NOT NULL,
    variety VARCHAR(50),
    sowing_date DATE,
    season VARCHAR(20)
);

-- 4. Loss Reports Table
CREATE TABLE loss_reports (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    farmer_id UUID NOT NULL REFERENCES users(id),
    farm_id UUID NOT NULL REFERENCES farms(id),
    crop_id UUID NOT NULL REFERENCES crops(id),
    incident_type VARCHAR(100) NOT NULL,
    incident_time TIMESTAMPTZ NOT NULL,
    reported_time TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    description TEXT,
    location GEOMETRY(Point, 4326) NOT NULL,
    status VARCHAR(30) DEFAULT 'submitted' CHECK (status IN ('pending_farmer_confirmation', 'submitted', 'under_review', 'verified', 'rejected', 'more_info_required')),
    priority VARCHAR(20) DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high', 'critical')),
    confidence_score NUMERIC(5,2) DEFAULT 0.00,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_loss_reports_location ON loss_reports USING GIST(location);
CREATE INDEX idx_loss_reports_status ON loss_reports(status);

-- 5. Evidence Table
CREATE TABLE evidence (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    loss_report_id UUID NOT NULL REFERENCES loss_reports(id) ON DELETE CASCADE,
    file_url VARCHAR(500) NOT NULL,
    evidence_type VARCHAR(20) DEFAULT 'photo',
    latitude NUMERIC(10,8),
    longitude NUMERIC(11,8),
    captured_at TIMESTAMPTZ,
    quality_score NUMERIC(5,2),
    perceptual_hash VARCHAR(64),
    hash_embedding vector(64),
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_evidence_phash ON evidence(perceptual_hash);

-- 6. AI Assessments Table
CREATE TABLE ai_assessments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    loss_report_id UUID NOT NULL REFERENCES loss_reports(id) ON DELETE CASCADE,
    crop_prediction VARCHAR(50) NOT NULL,
    damage_type VARCHAR(100) NOT NULL,
    damage_percentage NUMERIC(5,2) NOT NULL,
    confidence NUMERIC(5,2) NOT NULL,
    model_version VARCHAR(30) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 7. Weather Events Table
CREATE TABLE weather_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    loss_report_id UUID NOT NULL REFERENCES loss_reports(id) ON DELETE CASCADE,
    rainfall_mm NUMERIC(6,2),
    max_temperature NUMERIC(4,1),
    wind_speed_kmh NUMERIC(5,2),
    event_type VARCHAR(50),
    anomaly_score NUMERIC(5,2),
    source VARCHAR(50) DEFAULT 'Open-Meteo API',
    timestamp TIMESTAMPTZ NOT NULL
);

-- 8. Anomaly Flags Table
CREATE TABLE anomaly_flags (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    loss_report_id UUID NOT NULL REFERENCES loss_reports(id) ON DELETE CASCADE,
    flag_type VARCHAR(50) NOT NULL,
    severity VARCHAR(20) CHECK (severity IN ('info', 'warning', 'critical')),
    reason TEXT NOT NULL,
    score NUMERIC(5,2),
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 9. Case History Table (Audit Log)
CREATE TABLE case_history (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    loss_report_id UUID NOT NULL REFERENCES loss_reports(id) ON DELETE CASCADE,
    old_status VARCHAR(30),
    new_status VARCHAR(30) NOT NULL,
    changed_by UUID REFERENCES users(id),
    remarks TEXT,
    timestamp TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 10. Village Contacts Table (Phase 7)
CREATE TABLE village_contacts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    village VARCHAR(100) NOT NULL,
    district VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    pradhan_name VARCHAR(100) NOT NULL,
    pradhan_phone VARCHAR(20) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(village, district, state)
);

-- 11. Pradhan Notifications Table (Phase 7)
CREATE TABLE pradhan_notifications (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    village_contact_id UUID NOT NULL REFERENCES village_contacts(id) ON DELETE CASCADE,
    batch_id UUID NOT NULL,
    claim_count INT NOT NULL,
    message VARCHAR(500) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);
```
