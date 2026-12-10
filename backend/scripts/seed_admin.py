from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.db import create_engine  # noqa: E402
from app.modules.identity.bootstrap import bootstrap_organization  # noqa: E402


async def main() -> None:
    settings = get_settings()
    organization_name = os.environ.get("SEED_ORGANIZATION_NAME", "MARICO Demo")
    organization_slug = os.environ.get("SEED_ORGANIZATION_SLUG", "marico-demo")
    admin_email = os.environ.get("SEED_ADMIN_EMAIL", "admin@marico-demo.com")
    admin_name = os.environ.get("SEED_ADMIN_NAME", "MARICO Administrator")
    admin_password = os.environ.get("SEED_ADMIN_PASSWORD")

    if not admin_password:
        print(
            "SEED_ADMIN_PASSWORD is required. Set it in the environment and run again.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    if len(admin_password) < 12:
        print("SEED_ADMIN_PASSWORD must be at least 12 characters.", file=sys.stderr)
        raise SystemExit(2)

    engine = create_engine(settings)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            organization, user = await bootstrap_organization(
                session,
                organization_name=organization_name,
                organization_slug=organization_slug,
                admin_email=admin_email,
                admin_password=admin_password,
                admin_full_name=admin_name,
            )
            await session.commit()
            print(
                f"Seeded organisation {organization.slug!r} with admin {user.email!r} ({user.id})."
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
