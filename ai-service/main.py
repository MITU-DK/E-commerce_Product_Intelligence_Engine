import logging
import os
from contextlib import asynccontextmanager
from threading import Thread

from services.infra.telemetry import attach, configure_logging
from fastapi import FastAPI
from routers import agent, catalog, compare, decisions, health, ingest, jobs, recommendations, search

def warm():
    """Pay model and snapshot load costs before the first shopper does. Never blocks or fails startup."""
    from services.catalog import qdrant_store as store
    from services.search import learned, snapshot
    try:
        store.encoder().encode(["warm up"], show_progress_bar=False)
        mode = os.getenv("SEARCH_RERANK", "0")
        if mode in ("auto", "1", "learned"):
            learned.load(learned.artifact())
        if mode in ("auto", "1"):
            store.reranker().predict([("warm up", "warm up")])
        snapshot.active_snapshot()
    except LookupError:
        pass  # An empty installation has nothing to load yet.
    except Exception:
        logging.exception("Warm-up failed; the first search will load lazily")

@asynccontextmanager
async def lifespan(_app):
    if os.getenv("FACET_WARMUP") == "1":
        Thread(target=warm, daemon=True).start()
    yield

configure_logging()
app = FastAPI(title="Facet", lifespan=lifespan)

# Register routers
app.include_router(health.router)
app.include_router(ingest.router)
app.include_router(jobs.router)
app.include_router(search.router)
app.include_router(catalog.router)
app.include_router(decisions.router)
app.include_router(compare.router)

app.include_router(recommendations.router)
app.include_router(agent.router)
attach(app)
