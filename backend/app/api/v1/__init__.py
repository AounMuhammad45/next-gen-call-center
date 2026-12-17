from fastapi import APIRouter

from app.api.v1 import auth, campaigns, company, crm, dialer, monitoring, platform, preferences, recordings, reports, support, vicidial_plus

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(platform.router)
api_router.include_router(company.router)
api_router.include_router(crm.router)
api_router.include_router(campaigns.router)
api_router.include_router(telephony_router := __import__("app.api.v1.telephony", fromlist=["router"]).router)
api_router.include_router(dialer.router)
api_router.include_router(recordings.router)
api_router.include_router(monitoring.router)
api_router.include_router(preferences.router)
api_router.include_router(reports.router)
api_router.include_router(support.router)
api_router.include_router(vicidial_plus.router)
