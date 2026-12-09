import os
import re
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv


_LOCAL_ORIGIN_RE = re.compile(r"http://(?:localhost|127\.0\.0\.1):[1-9][0-9]{0,4}")
_HTTPS_ORIGIN_RE = re.compile(r"https://[A-Za-z0-9.-]+(?::[1-9][0-9]{0,4})?")


@dataclass(frozen=True)
class Settings:
    url: str
    publishable: str
    origin: str
    database_url: str = ""
    secret_key: str = ""
    gemini_api_key: str = ""
    handover_hmac_key: str = ""
    generation_model: str = "gemini-3.5-flash"
    embedding_model: str = "gemini-embedding-2"
    serverless: bool = False

    def __post_init__(self):
        if not re.fullmatch(r"https://[a-z0-9]{20}\.supabase\.co", self.url):
            raise ValueError("SUPABASE_URL must identify one hosted project")
        if not re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]+", self.publishable) or "REPLACE" in self.publishable:
            raise ValueError("Configure the project's publishable key")
        origins = [o.strip().rstrip("/") for o in self.origin.split(",") if o.strip()]
        if not origins or any(not (_LOCAL_ORIGIN_RE.fullmatch(o) or _HTTPS_ORIGIN_RE.fullmatch(o)) for o in origins):
            raise ValueError("WEB_ORIGIN must contain local HTTP or HTTPS origins")
        if self.secret_key and not self.secret_key.startswith("sb_secret_"):
            raise ValueError("SUPABASE_SECRET_KEY must be a server secret key")

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.origin.split(",") if o.strip()]

    @property
    def db_ready(self) -> bool:
        return bool(self.database_url)

    @property
    def storage_ready(self) -> bool:
        return bool(self.secret_key)

    @property
    def gemini_ready(self) -> bool:
        return bool(self.gemini_api_key)

    @classmethod
    def load(cls):
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        return cls(
            os.getenv("SUPABASE_URL", "").strip().rstrip("/"),
            os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip(),
            os.getenv("WEB_ORIGIN", "http://127.0.0.1:5173").strip(),
            database_url=os.getenv("DATABASE_URL", "").strip(),
            secret_key=os.getenv("SUPABASE_SECRET_KEY", "").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            handover_hmac_key=os.getenv("HANDOVER_HMAC_KEY", "").strip(),
            generation_model=os.getenv("GEMINI_GENERATION_MODEL", "gemini-3.5-flash").strip() or "gemini-3.5-flash",
            embedding_model=os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-2").strip() or "gemini-embedding-2",
            serverless=bool(os.getenv("VERCEL") or os.getenv("RECLAIM_SERVERLESS")),
        )
