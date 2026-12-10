"""Reset the local demo admin password.

This is a local development helper, not a production password-management flow.
It updates one existing user in the configured database.

Usage (from backend/):
    $env:DEMO_ADMIN_PASSWORD="MaricoDemo!2026"
    .venv\\Scripts\\python.exe scripts/reset_demo_password.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.db import create_engine  # noqa: E402
from app.modules.identity.models import User  # noqa: E402
from app.modules.identity.security import hash_password  # noqa: E402


async def main() -> None:
    email = os.environ.get("DEMO_ADMIN_EMAIL", "admin@marico-demo.com")
    password = os.environ.get("DEMO_ADMIN_PASSWORD")
    if not password or len(password) < 12:
        print(
            "DEMO_ADMIN_PASSWORD must be set and at least 12 characters.",
            file=sys.stderr,
        )
        raise SystemExit(2)

    settings = get_settings()
    engine = create_engine(settings)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            user = await session.scalar(select(User).where(User.email == email))
            if user is None:
                print(f"No user found for {email!r}. Run seed_admin.py first.", file=sys.stderr)
                raise SystemExit(2)
            user.password_hash = hash_password(password)
            await session.commit()
            print(f"Reset local demo password for {email}.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
