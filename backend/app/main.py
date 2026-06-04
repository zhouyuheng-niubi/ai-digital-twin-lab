from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.routers import (
    agent,
    alerts,
    assets,
    audit,
    auth,
    control,
    copilot,
    dashboard,
    energy,
    forecast,
    iot,
    knowledge,
    orgs,
    production,
    simulation,
    twins,
    users,
    workorders,
)

app = FastAPI(
    title="AI Digital Twin Platform",
    version="3.0.0",
    description="AI+数字孪生一体化平台",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(orgs.router)
app.include_router(users.router)
app.include_router(assets.router)
app.include_router(twins.router)
app.include_router(iot.router)
app.include_router(alerts.router)
app.include_router(workorders.router)
app.include_router(copilot.router)
app.include_router(knowledge.router)
app.include_router(simulation.router)
app.include_router(dashboard.router)
app.include_router(audit.router)
app.include_router(agent.router)
app.include_router(forecast.router)
app.include_router(energy.router)
app.include_router(control.router)
app.include_router(production.router)

static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/")
def home() -> FileResponse:
    return FileResponse(
        static_dir / "index.html",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "ai-digital-twin-platform", "version": "3.0.0"}


@app.on_event("startup")
def _start_scheduler():
    from backend.app.services.scheduler_service import scheduler_service
    scheduler_service.start(org_id="default")


@app.on_event("shutdown")
def _stop_scheduler():
    from backend.app.services.scheduler_service import scheduler_service
    scheduler_service.shutdown()
