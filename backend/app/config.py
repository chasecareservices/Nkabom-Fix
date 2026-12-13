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


_SERVERLESS = os.getenv("SERVERLESS", "1" if os.getenv("VERCEL") else "0") == "1"


@dataclass(frozen=True)
class Settings:
    # "development" (default) or "production". Production refuses unsafe defaults and never seeds demo accounts.
    app_env: str = os.getenv("APP_ENV", "development")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./nkabom.db")
    jwt_secret: str = os.getenv("JWT_SECRET", DEV_JWT_SECRET)
    jwt_ttl_minutes: int = int(os.getenv("JWT_TTL_MINUTES", "720"))
    contact_encryption_key: str = os.getenv("CONTACT_ENCRYPTION_KEY", "")
    upload_dir: str = os.getenv("UPLOAD_DIR", "./uploads")
    # Vercel caps request bodies at ~4.5 MB, so serverless defaults to 4 MB.
    max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_BYTES", str((4 if _SERVERLESS else 5) * 1024 * 1024)))
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()
        ]
    )
    duplicate_radius_m: float = _float("DUPLICATE_RADIUS_M", 50.0)
    auto_attach_radius_m: float = _float("AUTO_ATTACH_RADIUS_M", 15.0)
    text_similarity_threshold: float = _float("TEXT_SIMILARITY_THRESHOLD", 0.5)
    escalation_interval_seconds: int = int(os.getenv("ESCALATION_INTERVAL_SECONDS", "60"))
    run_background_jobs: bool = os.getenv("RUN_BACKGROUND_JOBS", "0" if _SERVERLESS else "1") == "1"
    priority_alpha: float = _float("PRIORITY_ALPHA", 1.0)
    priority_beta: float = _float("PRIORITY_BETA", 2.0)
    priority_gamma: float = _float("PRIORITY_GAMMA", 1.5)
    # Rounding for the public view: 3 decimals is roughly 110 m.
    public_location_decimals: int = int(os.getenv("PUBLIC_LOCATION_DECIMALS", "3"))
    public_rate_limit_per_minute: int = int(os.getenv("PUBLIC_RATE_LIMIT_PER_MINUTE", "30"))
    pilot_operating_cost: float | None = _opt_float("PILOT_OPERATING_COST")
    # Public address of the site, used for links in staff alerts, e.g. https://nkabom-fix.vercel.app
    public_url: str = os.getenv("PUBLIC_URL", "").rstrip("/")
    # --- Hire a fixer (paid private jobs). Fee is a percentage of the agreed price, kept by the platform.
    hire_platform_fee_percent: float = _float("HIRE_PLATFORM_FEE_PERCENT", 0.0)
    # A finished job the customer neither confirms nor disputes is completed automatically after this.
    hire_auto_confirm_hours: int = int(os.getenv("HIRE_AUTO_CONFIRM_HOURS", "48"))
    auto_migrate: bool = os.getenv("AUTO_MIGRATE", "0" if _SERVERLESS else "1") == "1"

    # --- Serverless hosting (Vercel sets VERCEL=1). No in-process background loop, no connection pool,
    # no migrations at start-up: those run from GitHub Actions instead (see docs/VERCEL_SUPABASE.md).
    serverless: bool = _SERVERLESS
    # Shared secret for the scheduled SLA check (Vercel Cron sends it as "Authorization: Bearer <CRON_SECRET>").
    cron_secret: str = os.getenv("CRON_SECRET", "")

    # --- File storage: "local" (disk, UPLOAD_DIR) or "supabase" (private Supabase Storage bucket).
    storage_backend: str = os.getenv("STORAGE_BACKEND", "local")
    supabase_url: str = os.getenv("SUPABASE_URL", "").rstrip("/")
    supabase_service_key: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    supabase_bucket: str = os.getenv("SUPABASE_STORAGE_BUCKET", "evidence")

    # --- WhatsApp Cloud API (Meta). Leave WHATSAPP_TOKEN empty to keep the mock provider.
    whatsapp_token: str = os.getenv("WHATSAPP_TOKEN", "")
    whatsapp_phone_number_id: str = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
    whatsapp_app_secret: str = os.getenv("WHATSAPP_APP_SECRET", "")
    whatsapp_verify_token: str = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
    # Approved template for updates sent more than 24 h after the resident's last message.
    # It must have one body variable, e.g. "Update on your Nkabom Fix report: {{1}}".
    whatsapp_template_name: str = os.getenv("WHATSAPP_TEMPLATE_NAME", "ticket_update")
    whatsapp_template_language: str = os.getenv("WHATSAPP_TEMPLATE_LANGUAGE", "en")
    # Approved template for alerts to staff (fixers, coordinators, oversight), one body variable,
    # e.g. "Nkabom Fix job alert: {{1}}". Staff rarely message first, so most alerts use it.
    whatsapp_staff_template_name: str = os.getenv("WHATSAPP_STAFF_TEMPLATE_NAME", "staff_alert")
    graph_api_version: str = os.getenv("GRAPH_API_VERSION", "v25.0")
    # Used to turn local numbers (0244...) into international format (233244...).
    default_country_code: str = os.getenv("DEFAULT_COUNTRY_CODE", "233")

    # --- SMS through SMS Gate (an Android phone as the SMS sender, https://sms-gate.app).
    # Cloud mode: the username and password shown in the app under "Cloud server". Empty = no SMS sent.
    sms_gate_url: str = os.getenv("SMS_GATE_URL", "https://api.sms-gate.app/3rdparty/v1").rstrip("/")
    sms_gate_username: str = os.getenv("SMS_GATE_USERNAME", "")
    sms_gate_password: str = os.getenv("SMS_GATE_PASSWORD", "")

    # --- Email over SMTP (the same settings Nodemailer would use: Gmail app password, Zoho, Brevo...).
    smtp_host: str = os.getenv("SMTP_HOST", "")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))  # 587 = STARTTLS, 465 = SSL
    smtp_username: str = os.getenv("SMTP_USERNAME", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_from: str = os.getenv("SMTP_FROM", "")  # e.g. "Nkabom Fix <hello@example.com>"

    # --- Google Cloud Translation (v2, API key). Empty = no translation (English only).
    google_translate_api_key: str = os.getenv("GOOGLE_TRANSLATE_API_KEY", "")
    default_language: str = "en"

    @property
    def whatsapp_enabled(self) -> bool:
        return bool(self.whatsapp_token and self.whatsapp_phone_number_id)

    @property
    def sms_enabled(self) -> bool:
        return bool(self.sms_gate_username and self.sms_gate_password)

    @property
    def email_enabled(self) -> bool:
        return bool(self.smtp_host and (self.smtp_from or self.smtp_username))

    @property
    def translation_enabled(self) -> bool:
        return bool(self.google_translate_api_key)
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
        if self.storage_backend == "supabase" and not (self.supabase_url and self.supabase_service_key):
            problems.append("STORAGE_BACKEND=supabase needs SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY")
        if self.whatsapp_enabled and not (self.whatsapp_app_secret and self.whatsapp_verify_token):
            problems.append("WhatsApp needs WHATSAPP_APP_SECRET (webhook signatures) and WHATSAPP_VERIFY_TOKEN")
        if self.serverless and self.storage_backend != "supabase":
            problems.append("Serverless hosting has no lasting disk: set STORAGE_BACKEND=supabase")
        if self.serverless and not self.cron_secret:
            problems.append("CRON_SECRET must be set so the scheduled SLA check can run")
        if problems:
            raise RuntimeError("Unsafe production configuration:\n  - " + "\n  - ".join(problems))


settings = Settings()
