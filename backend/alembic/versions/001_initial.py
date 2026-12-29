"""Frozen schema preceding the original incremental migration."""
from alembic import op
import sqlalchemy as sa

revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # Existing installations predate Alembic and already have these tables.
    if sa.inspect(op.get_bind()).has_table("farms"):
        return

    op.execute("""
        CREATE TABLE users (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            name VARCHAR(100) NOT NULL,
            phone VARCHAR(20) NOT NULL,
            hashed_password VARCHAR(255) NOT NULL,
            role VARCHAR(20) NOT NULL,
            language VARCHAR(10) NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            UNIQUE (phone)
        )
    """)
    op.execute("""
        CREATE TABLE village_contacts (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            village VARCHAR(100) NOT NULL,
            district VARCHAR(100) NOT NULL,
            state VARCHAR(100) NOT NULL,
            pradhan_name VARCHAR(100) NOT NULL,
            pradhan_phone VARCHAR(20) NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT uq_village_contacts_location UNIQUE (village, district, state)
        )
    """)
    op.execute("""
        CREATE TABLE auth_audit_log (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            user_id UUID,
            phone_attempted VARCHAR(20),
            event_type VARCHAR(30) NOT NULL,
            ip_address VARCHAR(45),
            detail TEXT,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
        )
    """)
    op.execute("""
        CREATE TABLE farms (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            farmer_id UUID NOT NULL,
            farm_name VARCHAR(100) NOT NULL,
            area_acres NUMERIC(6, 2) NOT NULL,
            village VARCHAR(100) NOT NULL,
            district VARCHAR(100) NOT NULL,
            state VARCHAR(100) NOT NULL,
            location geometry(POINT,4326) NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(farmer_id) REFERENCES users (id) ON DELETE CASCADE
        )
    """)
    op.execute('CREATE INDEX idx_farms_farmer ON farms (farmer_id)')
    op.execute('CREATE INDEX idx_farms_location ON farms USING gist (location)')
    op.execute("""
        CREATE TABLE refresh_tokens (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            user_id UUID NOT NULL,
            token_hash VARCHAR(64) NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            revoked BOOLEAN NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
        )
    """)
    op.execute('CREATE UNIQUE INDEX ix_refresh_tokens_token_hash ON refresh_tokens (token_hash)')
    op.execute('CREATE INDEX ix_refresh_tokens_user_id ON refresh_tokens (user_id)')
    op.execute("""
        CREATE TABLE crops (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            farm_id UUID NOT NULL,
            crop_type VARCHAR(50) NOT NULL,
            variety VARCHAR(50),
            sowing_date DATE,
            season VARCHAR(20),
            PRIMARY KEY (id),
            FOREIGN KEY(farm_id) REFERENCES farms (id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE TABLE loss_reports (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            farmer_id UUID NOT NULL,
            farm_id UUID NOT NULL,
            crop_id UUID NOT NULL,
            incident_type VARCHAR(100) NOT NULL,
            incident_time TIMESTAMP WITH TIME ZONE NOT NULL,
            reported_time TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            description TEXT,
            location geometry(POINT,4326) NOT NULL,
            status VARCHAR(30) NOT NULL,
            priority VARCHAR(20) NOT NULL,
            confidence_score NUMERIC(5, 2) NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(farmer_id) REFERENCES users (id),
            FOREIGN KEY(farm_id) REFERENCES farms (id),
            FOREIGN KEY(crop_id) REFERENCES crops (id)
        )
    """)
    op.execute('CREATE INDEX idx_loss_reports_location ON loss_reports USING gist (location)')
    op.execute('CREATE INDEX idx_loss_reports_status ON loss_reports (status)')
    op.execute("""
        CREATE TABLE ai_assessments (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            loss_report_id UUID NOT NULL,
            crop_prediction VARCHAR(50) NOT NULL,
            damage_type VARCHAR(100) NOT NULL,
            damage_percentage NUMERIC(5, 2) NOT NULL,
            confidence NUMERIC(5, 2) NOT NULL,
            model_version VARCHAR(30) NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(loss_report_id) REFERENCES loss_reports (id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE TABLE anomaly_flags (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            loss_report_id UUID NOT NULL,
            flag_type VARCHAR(50) NOT NULL,
            severity VARCHAR(20) NOT NULL,
            reason TEXT NOT NULL,
            score NUMERIC(5, 2),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(loss_report_id) REFERENCES loss_reports (id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE TABLE case_history (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            loss_report_id UUID NOT NULL,
            old_status VARCHAR(30),
            new_status VARCHAR(30) NOT NULL,
            changed_by UUID,
            remarks TEXT,
            timestamp TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(loss_report_id) REFERENCES loss_reports (id) ON DELETE CASCADE,
            FOREIGN KEY(changed_by) REFERENCES users (id)
        )
    """)
    op.execute("""
        CREATE TABLE evidence (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            loss_report_id UUID NOT NULL,
            file_url VARCHAR(500) NOT NULL,
            evidence_type VARCHAR(20) NOT NULL,
            latitude NUMERIC(10, 8),
            longitude NUMERIC(11, 8),
            captured_at TIMESTAMP WITH TIME ZONE,
            quality_score NUMERIC(5, 2),
            perceptual_hash VARCHAR(64),
            hash_embedding VECTOR(64),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(loss_report_id) REFERENCES loss_reports (id) ON DELETE CASCADE
        )
    """)
    op.execute('CREATE INDEX idx_evidence_phash ON evidence (perceptual_hash)')
    op.execute("""
        CREATE TABLE weather_events (
            id UUID DEFAULT uuid_generate_v4() NOT NULL,
            loss_report_id UUID,
            rainfall_mm NUMERIC(6, 2),
            max_temperature NUMERIC(4, 1),
            wind_speed_kmh NUMERIC(5, 2),
            event_type VARCHAR(50),
            anomaly_score NUMERIC(5, 2),
            source VARCHAR(50) NOT NULL,
            timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(loss_report_id) REFERENCES loss_reports (id) ON DELETE CASCADE
        )
    """)


def downgrade():
    raise RuntimeError("The pre-Alembic schema may contain existing user data")
