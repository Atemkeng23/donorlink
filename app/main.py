import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import __version__
from app.config import Settings
from app.metrics import STOCK, setup_metrics
from app.models import Base
from app.routes import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("donorlink")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory, started with: uvicorn app.main:create_app --factory"""
    settings = settings or Settings.from_env()
    is_sqlite = settings.database_url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args)
    session_factory = sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # The database may start after the API (Compose, Kubernetes): retry for about 30 s.
        for attempt in range(1, 11):
            try:
                Base.metadata.create_all(engine)
                break
            except Exception as exc:
                if attempt == 10:
                    raise
                log.warning("database not ready (attempt %s/10): %s", attempt, type(exc).__name__)
                time.sleep(3)
        STOCK.session_factory = session_factory
        log.info("DonorLink %s started", __version__)
        yield
        engine.dispose()

    app = FastAPI(
        title="DonorLink",
        version=__version__,
        description="Blood donation centres: donors, appointments and blood stock.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.session_factory = session_factory
    setup_metrics(app)
    app.include_router(router)
    return app
