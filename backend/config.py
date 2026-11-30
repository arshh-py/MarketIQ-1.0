"""
MarketIQ configuration management.
Reads API keys and runtime configuration exclusively from environment variables.
Never hardcodes or exposes secret keys in API responses.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")


def _env_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    """Application settings loaded from environment variables."""

    @property
    def app_name(self) -> str:
        return os.getenv("MARKETIQ_APP_NAME", "MarketIQ")

    @property
    def database_url(self) -> str:
        default_sqlite = f"sqlite:///{(BASE_DIR / 'seo_rank_tracker.db').as_posix()}"
        return os.getenv("DATABASE_URL", default_sqlite)

    @property
    def sqlite_path(self) -> str:
        url = self.database_url
        if url.startswith("sqlite:///"):
            return url.replace("sqlite:///", "", 1)
        return str(BASE_DIR / "seo_rank_tracker.db")

    # SERP Provider settings
    @property
    def serp_provider(self) -> str:
        explicit = os.getenv("SERP_PROVIDER", "").strip().lower()
        if explicit:
            return explicit
        if os.getenv("SPACESERP_API_KEY"):
            return "spaceserp"
        if os.getenv("SCRAPINGDOG_API_KEY"):
            return "scrapingdog"
        if os.getenv("SERPER_API_KEY"):
            return "serper"
        if os.getenv("SERPAPI_KEY"):
            return "serpapi"
        return "demo"

    @property
    def spaceserp_api_key(self) -> str:
        return os.getenv("SPACESERP_API_KEY", "").strip()

    @property
    def scrapingdog_api_key(self) -> str:
        return os.getenv("SCRAPINGDOG_API_KEY", "").strip()

    @property
    def serper_api_key(self) -> str:
        return os.getenv("SERPER_API_KEY", "").strip()

    @property
    def serpapi_key(self) -> str:
        return os.getenv("SERPAPI_KEY", "").strip()

    @property
    def grepwords_api_key(self) -> str:
        return os.getenv("GREPWORDS_API_KEY", "").strip()

    # LLM Provider settings
    @property
    def llm_provider(self) -> str:
        explicit = os.getenv("LLM_PROVIDER", "").strip().lower()
        if explicit:
            return explicit
        if os.getenv("GEMINI_API_KEY"):
            return "gemini"
        if os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY"):
            return "openai"
        if os.getenv("ANTHROPIC_API_KEY"):
            return "anthropic"
        if self.scrapingdog_api_key:
            return "scrapingdog"
        return "demo"

    @property
    def llm_api_key(self) -> str:
        provider = self.llm_provider
        if provider == "scrapingdog":
            return self.scrapingdog_api_key
        if provider == "gemini":
            return os.getenv("GEMINI_API_KEY", "") or os.getenv("LLM_API_KEY", "")
        if provider == "anthropic":
            return os.getenv("ANTHROPIC_API_KEY", "") or os.getenv("LLM_API_KEY", "")
        return os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")

    @property
    def llm_model(self) -> str:
        if self.llm_provider == "scrapingdog":
            return "Google AI Mode via Scrapingdog (model unspecified)"
        explicit = os.getenv("LLM_MODEL", "").strip()
        if explicit:
            return explicit
        provider = self.llm_provider
        if provider == "gemini":
            return "gemini-2.0-flash"
        if provider == "anthropic":
            return "claude-3-5-haiku-latest"
        return "gpt-4o-mini"

    @property
    def llm_base_url(self) -> str:
        return os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")

    # Research Provider settings
    @property
    def research_provider(self) -> str:
        return os.getenv("RESEARCH_PROVIDER", "openalex").strip().lower()

    @property
    def openalex_email(self) -> str:
        return os.getenv("OPENALEX_EMAIL", "").strip()

    @property
    def semantic_scholar_api_key(self) -> str:
        return os.getenv("SEMANTIC_SCHOLAR_API_KEY", "").strip()

    # Mode & Limits
    @property
    def force_demo_mode(self) -> bool:
        return _env_bool("DEMO_MODE", False)

    @property
    def is_serp_demo(self) -> bool:
        if self.force_demo_mode:
            return True
        p = self.serp_provider
        if p == "spaceserp":
            return not bool(self.spaceserp_api_key)
        if p == "scrapingdog":
            return not bool(self.scrapingdog_api_key)
        if p == "serper":
            return not bool(self.serper_api_key)
        if p == "serpapi":
            return not bool(self.serpapi_key)
        return True

    @property
    def is_llm_demo(self) -> bool:
        if self.force_demo_mode:
            return True
        if self.llm_provider == "ollama":
            return False
        if self.llm_provider == "demo":
            return True
        return not bool(self.llm_api_key)

    @property
    def request_timeout_seconds(self) -> float:
        try:
            return float(os.getenv("REQUEST_TIMEOUT_SECONDS", "20"))
        except ValueError:
            return 20.0

    @property
    def cors_origins(self) -> list[str]:
        raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        return [o.strip() for o in raw.split(",") if o.strip()]

    def public_summary(self) -> Dict[str, Any]:
        """Return non-secret configuration status safe for frontend display."""
        return {
            "app_name": self.app_name,
            "database_backend": "sqlite" if self.database_url.startswith("sqlite") else "postgresql",
            "force_demo_mode": self.force_demo_mode,
            "serp": {
                "provider": "demo" if self.is_serp_demo else self.serp_provider,
                "configured_provider": self.serp_provider,
                "is_demo": self.is_serp_demo,
                "spaceserp_configured": bool(self.spaceserp_api_key),
                "scrapingdog_configured": bool(self.scrapingdog_api_key),
                "serper_configured": bool(self.serper_api_key),
                "serpapi_configured": bool(self.serpapi_key),
                "grepwords_configured": bool(self.grepwords_api_key),
            },
            "llm": {
                "provider": "demo" if self.is_llm_demo else self.llm_provider,
                "configured_provider": self.llm_provider,
                "model": self.llm_model,
                "is_demo": self.is_llm_demo,
                "api_key_configured": bool(self.llm_api_key),
            },
            "research": {
                "provider": self.research_provider,
                "openalex_polite_email_configured": bool(self.openalex_email),
                "semantic_scholar_key_configured": bool(self.semantic_scholar_api_key),
                "requires_api_key": False,
            },
            "gsc": {
                "configured": bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET")),
            },
        }


settings = Settings()
