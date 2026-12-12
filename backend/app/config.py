"""Runtime settings, read from environment variables with pilot-safe defaults."""
import os
from dataclasses import dataclass, field


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw not in (None, "") else default


def _opt_float(name: str) -> float | None:
    raw = os.getenv(name)
    return float(raw) if raw not in (None, "") else None


DEV_JWT_SECRET = "dev-only-insecure-secret-change-me-before-any-deployment"


@dataclass(frozen=True)
class Settings:
    # "development" (default) or "production". Production refuses unsafe defaults and never seeds demo accounts.
    app_env: str = os.getenv("APP_ENV", "development")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./nkabom.db")
    jwt_secret: str = os.getenv("JWT_SECRET", DEV_JWT_SECRET)
    jwt_ttl_minutes: int = int(os.getenv("JWT_TTL_MINUTES", "720"))
    contact_encryption_key: str = os.getenv("CONTACT_ENCRYPTION_KEY", "")
    upload_dir: str = os.getenv("UPLOAD_DIR", "./uploads")
    max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024)))
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()
        ]
    )
    duplicate_radius_m: float = _float("DUPLICATE_RADIUS_M", 50.0)
    auto_attach_radius_m: float = _float("AUTO_ATTACH_RADIUS_M", 15.0)
    text_similarity_threshold: float = _float("TEXT_SIMILARITY_THRESHOLD", 0.5)
    escalation_interval_seconds: int = int(os.getenv("ESCALATION_INTERVAL_SECONDS", "60"))
    run_background_jobs: bool = os.getenv("RUN_BACKGROUND_JOBS", "1") == "1"
    priority_alpha: float = _float("PRIORITY_ALPHA", 1.0)
    priority_beta: float = _float("PRIORITY_BETA", 2.0)
    priority_gamma: float = _float("PRIORITY_GAMMA", 1.5)
    # Rounding for the public view: 3 decimals is roughly 110 m.
    public_location_decimals: int = int(os.getenv("PUBLIC_LOCATION_DECIMALS", "3"))
    public_rate_limit_per_minute: int = int(os.getenv("PUBLIC_RATE_LIMIT_PER_MINUTE", "30"))
    pilot_operating_cost: float | None = _opt_float("PILOT_OPERATING_COST")
    auto_migrate: bool = os.getenv("AUTO_MIGRATE", "1") == "1"
    seed_demo_data: bool = os.getenv("SEED_DEMO_DATA", "0" if os.getenv("APP_ENV") == "production" else "1") == "1"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def check_production_safety(self) -> None:
        """Fail fast instead of running a production pilot with development secrets."""
        if not self.is_production:
            return
        problems = []
        if self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32:
            problems.append("JWT_SECRET must be set to a random value of at least 32 characters")
        if not self.contact_encryption_key:
            problems.append("CONTACT_ENCRYPTION_KEY must be set (Fernet key)")
        if self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL must point to PostgreSQL in production")
        if self.seed_demo_data:
            problems.append("SEED_DEMO_DATA must be 0 in production (demo accounts use a public password)")
        if problems:
            raise RuntimeError("Unsafe production configuration:\n  - " + "\n  - ".join(problems))


settings = Settings()
