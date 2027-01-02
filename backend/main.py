from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.api.alerts import router as alerts_router
from backend.api.auth import router as auth_router
from backend.api.dashboard import router as dashboard_router
from backend.api.demo import router as demo_router
from backend.api.inspections import router as inspections_router
from backend.api.machines import router as machines_router
from backend.api.maintenance import router as maintenance_router
from backend.api.predictions import router as predictions_router
from backend.api.reports import router as reports_router
from backend.api.sensors import router as sensors_router
from backend.api.settings import router as settings_router
from backend.api.simulator import router as simulator_router
from backend.api.technicians import router as technicians_router
from backend.core.config import settings
from backend.services.ws_manager import ws_manager

FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Backend API for real-time workshop machine monitoring and failure forecasting.",
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(machines_router)
app.include_router(technicians_router)
app.include_router(maintenance_router)
app.include_router(sensors_router)
app.include_router(simulator_router)
app.include_router(predictions_router)
app.include_router(alerts_router)
app.include_router(inspections_router)
app.include_router(settings_router)
app.include_router(dashboard_router)
app.include_router(demo_router)
app.include_router(reports_router)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_frontend() -> FileResponse:
    """Serve the Workshop Machine Failure Forecaster web dashboard."""
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.websocket("/ws/live")
async def websocket_live_stream(websocket: WebSocket) -> None:
    """Real-time WebSocket stream broadcasting sensor readings and future alerts."""
    await ws_manager.connect(websocket)
    try:
        while True:
            # Keep connection open; ignore any client ping/text frames
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)


@app.get("/health", tags=["System"])
def health_check() -> dict[str, str]:
    """Basic health-check endpoint to verify the backend server is running."""
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
