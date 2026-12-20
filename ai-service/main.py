from services.telemetry import attach
from fastapi import FastAPI
from routers import health, ingest, embed, search, query, compare, recommendations

app = FastAPI(title="E-commerce Product Intelligence AI Service")


# Register routers
app.include_router(health.router)
app.include_router(ingest.router)
app.include_router(embed.router)
app.include_router(search.router)
app.include_router(query.router)
app.include_router(compare.router)

app.include_router(recommendations.router)
attach(app)
