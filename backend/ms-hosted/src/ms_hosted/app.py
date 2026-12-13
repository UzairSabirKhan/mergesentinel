"""The hosted FastAPI app: webhook receiver and dashboard API in one process (demo slice)."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ms_hosted.api import router as api_router
from ms_hosted.db import make_engine
from ms_hosted.secrets import SecretBox
from ms_hosted.settings import Settings
from ms_hosted.webhooks import router as webhook_router


def create_app(
    settings: Settings | None = None, *, engine=None, box: SecretBox | None = None, verifier=None
) -> FastAPI:  # noqa: ANN001
    settings = settings or Settings.from_env()
    app = FastAPI(title="MergeSentinel", docs_url=None, redoc_url=None)
    app.state.settings = settings
    app.state.engine = engine or make_engine(settings.database_url)
    app.state.box = box or SecretBox(settings.fernet_key)
    app.state.verifier = verifier
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.dashboard_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(webhook_router)
    app.include_router(api_router)
    return app
