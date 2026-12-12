"""Runtime settings, read from environment variables with pilot-safe defaults."""
import os
from dataclasses import dataclass, field


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw not in (None, "") else default


def _opt_float(name: str) -> float | None:
    raw = os.getenv(name)
    return float(raw) if raw not in (None, "") else None


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./nkabom.db")
    jwt_secret: str = os.getenv("JWT_SECRET", "dev-only-insecure-secret-change-me-before-any-deployment")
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


settings = Settings()
