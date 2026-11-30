from .analytics import router as analytics_router
from .discovery import router as discovery_router
from .settings_jobs import router as settings_jobs_router

__all__ = ["discovery_router", "analytics_router", "settings_jobs_router"]
