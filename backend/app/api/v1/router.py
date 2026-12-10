from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import admin, audit, auth, health, sales, telephony, voice

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(admin.router)
api_router.include_router(audit.router)
api_router.include_router(sales.router)
api_router.include_router(telephony.router)
api_router.include_router(voice.router)

__all__ = ["api_router"]
