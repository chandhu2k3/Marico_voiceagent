from __future__ import annotations

# Import model modules so Alembic and application metadata see every table.
import app.modules.audit.models
import app.modules.identity.models
import app.modules.platform.models
import app.modules.sales.models  # noqa: F401
from app.db.base import Base

__all__ = ["Base"]
