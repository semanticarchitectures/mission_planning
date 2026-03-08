"""FastAPI main application."""

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from apps.planning_api.database import init_db, get_db
from apps.planning_api.auth import create_api_key
from apps.planning_api.rate_limiter import limiter, SSEAwareRateLimitMiddleware
from apps.planning_api.routers import sessions, analysis, coas
from apps.planning_api.routers import nl_interface, fragord


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown."""
    # Startup
    await init_db()
    yield
    # Shutdown


app = FastAPI(
    title="Mission Planning API",
    version="0.6.0",
    description="AI-assisted airlift mission planning — Phase 6",
    lifespan=lifespan,
)

# Add rate limiter state
app.state.limiter = limiter
app.add_middleware(SSEAwareRateLimitMiddleware)

# Add CORS middleware (development only)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(sessions.router)
app.include_router(analysis.router)
app.include_router(coas.router)
app.include_router(nl_interface.router)
app.include_router(fragord.router)


@app.get("/health")
async def health() -> dict:
    """Health check endpoint."""
    return {
        "status": "ok",
        "version": "0.6.0",
    }


@app.post("/api/v1/admin/keys")
async def create_admin_key(
    client_name: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create a new API key (development only)."""
    raw_key, record = await create_api_key(client_name, db)
    await db.commit()

    return {
        "key": raw_key,
        "client_name": record.client_name,
        "created_at": record.created_at.isoformat(),
        "note": "Save this key securely. It will not be shown again.",
    }


@app.exception_handler(ValueError)
async def value_error_handler(request, exc):
    """Handle ValueError as 400."""
    return JSONResponse(
        status_code=400,
        content={"detail": str(exc)}
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request, exc):
    """Handle generic exceptions as 500."""
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )
