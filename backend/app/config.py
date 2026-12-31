from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",  # Compose shares this env file.
        hide_input_in_errors=True,
    )

    # App
    app_env: str = "development"
    app_secret_key: str = Field(min_length=1, repr=False)

    @model_validator(mode="after")
    def check_signing_key(self):
        if self.app_env.lower() not in {"development", "test"} and len(self.app_secret_key.strip()) < 32:
            raise ValueError("Use a private APP_SECRET_KEY of at least 32 characters")
        return self

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    hindi_font_path: str | None = None
    weather_monitor_enabled: bool = False
    minio_public_endpoint: str | None = None
    minio_region: str = "us-east-1"
    minio_public_secure: bool = True
    app_algorithm: str = "HS256"

    # CHANGED: 1440 (24h) -> 30 minutes. Access tokens should be short-lived.
    access_token_expire_minutes: int = 30

    # NEW: Refresh tokens are long-lived and used to silently reissue access tokens.
    refresh_token_expire_days: int = 30

    # PostgreSQL
    database_url: str

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_stream_name: str = "fasalrakshak:events"
    redis_consumer_group: str = "ai_workers"

    # MinIO
    minio_endpoint: str
    minio_access_key: str
    minio_secret_key: str
    minio_bucket_name: str = "fasalrakshak-evidence"
    minio_secure: bool = False
    minio_presigned_expiry_seconds: int = 3600

    # Open-Meteo
    open_meteo_base_url: str = "https://archive-api.open-meteo.com/v1/archive"
    # NEW — Phase 6 Task 1: current/forecast endpoint for proactive polling
    # (open_meteo_base_url above stays as-is — it's the historical archive API
    # used by weather_service.py for post-hoc correlation on filed claims).
    open_meteo_forecast_url: str = "https://api.open-meteo.com/v1/forecast"

    # NEW — Phase 6 Task 1: proactive weather monitoring background job
    weather_poll_interval_seconds: int = 3600  # poll every hour
    weather_grid_size_degrees: float = 0.5  # ~55km grid cells used to cluster farms into "regions"
    weather_event_radius_km: float = 35.0  # Task 2: farms within this radius of an event are matched
    weather_severe_rainfall_mm: float = 50.0  # daily/current rainfall that triggers a flood signal
    weather_severe_wind_kmh: float = 60.0  # triggers a windstorm/cyclone signal
    weather_severe_heat_c: float = 42.0  # triggers a heat/drought-risk signal
    weather_severe_frost_c: float = 2.0  # triggers a frost/cold-snap signal

    # Phase 5.3 — brute-force protection
    login_fail_limit: int = 5
    login_fail_window_seconds: int = 900  # 15 min window to accumulate failures
    login_lockout_seconds: int = 900  # 15 min lock once limit is hit

    # 5.3.4 — plain IP throttles (no lockout escalation, just spam/abuse guard)
    register_limit: int = 5
    register_window_seconds: int = 3600  # 5 accounts/hour/IP
    refresh_limit: int = 30
    refresh_window_seconds: int = 900  # 30 refreshes/15min/IP — generous, legit clients refresh often
    admin_users_limit: int = 10
    admin_users_window_seconds: int = 3600  # 10 provisioned accounts/hour/IP

    # 5.3.5 — coarse global throttle (middleware, applies to ALL routes)
    global_rate_limit: int = 100
    global_rate_limit_window_seconds: int = 60  # 100 req/min/IP

    # 5.4.3 — upload hardening
    max_upload_size_bytes: int = 10 * 1024 * 1024  # 10 MB cap on evidence images

    # Phase H — EXIF geotag verification
    # Maximum great-circle distance (km) between the EXIF GPS fix and the
    # farmer-reported farm location before a location_mismatch flag is raised.
    # 5 km is generous enough to account for GPS drift in rural areas while
    # still catching photos taken in a completely different district.
    exif_geotag_tolerance_km: float = 5.0

    # AI / CV thresholds
    blur_threshold: float = 80.0
    phash_hamming_threshold: int = 4
    cv_model_name: str = "mobilenet_v3_small"
    cv_num_classes: int = 9
    cv_model_version: str = "v1.0.0-pretrained"

    # Phase D — Pradhan SMS dispatch via AWS SNS.
    # Credentials are NOT stored here — boto3 picks them up from the
    # standard chain (env vars / IAM role / ~/.aws/credentials). This only
    # holds non-secret config.
    aws_region: str = "ap-south-1"
    # Optional branded sender ID — only honoured by SNS in regions that
    # support alphanumeric sender IDs (India does). Falls back to a
    # carrier-assigned number if unset or unsupported.
    sns_sms_sender_id: str | None = "FASALRK"
    # Leave messages pending unless live dispatch is explicitly enabled.
    notification_dispatch_enabled: bool = False
    notification_dispatch_poll_interval_seconds: int = 300  # 5 min
    # Default country calling code prepended to phone numbers stored
    # without a leading '+' — SNS requires E.164 format.
    default_country_calling_code: str = "+91"


settings = Settings()
