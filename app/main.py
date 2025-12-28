from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.api.v1.routes import router as api_v1_router
from app.api.v1.auth import router as auth_router  # <-- NEW
from app.api.v1.banking import router as banking_router   # <-- NEW
from app.api.v1.budget import router as budget_router
from app.api.v1.notifications import router as notifications_router
from app.services.scheduler_jobs import scheduler, run_daily_budget_coach_notifications
from app.api.v1.debug import router as debug_router
from app.api.v1.app import router as app_router  # <-- NEW
from app.api.v1.onboarding import router as onboarding_router
from app.api.v1.profile import router as profile_router
from app.api.v1.coach import router as coach_router
from app.api.v1.cash import router as cash_router
from app.api.v1.banking_callback_tink import router as banking_callback_tink_router
from app.api.v1.investments import router as investments_router
from app.api.v1.account import router as account_router
from app.api.v1.envelopes import router as envelopes_router

settings = get_settings()

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # en dev seulement
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 🔹 ICI : on ajoute les events startup / shutdown
@app.on_event("startup")
async def startup_event():
    # ⚠️ DEV : toutes les 2 minutes pour tester
    # Tu pourras ensuite passer sur un cron "hour=20" par ex.
    scheduler.add_job(
        run_daily_budget_coach_notifications,
        "interval",
        minutes=2,
    )
    scheduler.start()


@app.on_event("shutdown")
async def shutdown_event():
    scheduler.shutdown()
# 🔹 Fin des events

app.include_router(api_v1_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(banking_router, prefix="/api/v1")  # <-- NEW
app.include_router(budget_router, prefix="/api/v1")   # <-- NEW
app.include_router(notifications_router, prefix="/api/v1")  # <-- NEW
app.include_router(debug_router, prefix="/api/v1")  # <-- NEW
app.include_router(app_router, prefix="/api/v1")  # <-- NEW
app.include_router(onboarding_router, prefix="/api/v1")
app.include_router(profile_router, prefix="/api/v1")
app.include_router(coach_router, prefix="/api/v1")
app.include_router(cash_router, prefix="/api/v1")

app.include_router(banking_callback_tink_router, prefix="/api/v1")
app.include_router(investments_router, prefix="/api/v1")
app.include_router(account_router, prefix="/api/v1")
app.include_router(envelopes_router, prefix="/api/v1")