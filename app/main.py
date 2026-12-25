from fastapi import FastAPI

from app.config import get_settings
from app.sync.whoop_routes import router as whoop_router


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
)

app.include_router(whoop_router)


@app.get("/")
def root():
    return {
        "application": settings.app_name,
        "version": "0.1.0",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "environment": settings.app_env,
    }