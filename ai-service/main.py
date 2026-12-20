from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import health, ingest, embed, search, query, compare, recommendations

app = FastAPI(title="E-commerce Product Intelligence AI Service")

# Allow requests from the main server/frontend without it blocked by browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(health.router)
app.include_router(ingest.router)
app.include_router(embed.router)
app.include_router(search.router)  
app.include_router(query.router)   # Phase 5: Query Understanding
app.include_router(compare.router) # Phase 9: Product Comparison

app.include_router(recommendations.router)
