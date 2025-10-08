"""Main FastAPI application for DOME IED."""

import time
from contextlib import asynccontextmanager
from typing import Dict, Any

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

from dome_ied.api.routes import events, subscriptions, health, admin
from dome_ied.config.settings import get_settings
from dome_ied.utils.logging import setup_logging, get_logger
from dome_ied.core.distributor import EventDistributor

# Setup logging
setup_logging()
logger = get_logger(__name__)

# Metrics
REQUEST_COUNT = Counter(
    'http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)

REQUEST_DURATION = Histogram(
    'http_request_duration_seconds',
    'HTTP request duration',
    ['method', 'endpoint']
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    logger.info("Starting DOME IED application")
    settings = get_settings()
    logger.info(f"Environment: {settings.environment}")
    
    # Initialize EventDistributor
    distributor = EventDistributor(settings)
    await distributor.initialize()
    
    # Store distributor in app state for access in routes
    app.state.distributor = distributor
    
    logger.info("DOME IED application startup complete")
    
    yield
    
    # Shutdown
    logger.info("Shutting down DOME IED application")
    
    # Shutdown EventDistributor
    if hasattr(app.state, 'distributor'):
        await app.state.distributor.shutdown()
    
    logger.info("DOME IED application shutdown complete")
    # TODO: Cleanup resources


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    settings = get_settings()
    
    app = FastAPI(
        title="DOME Interchain Event Distributor",
        description="High-performance middleware for distributing events across multiple blockchain networks",
        version="1.0.0",
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        lifespan=lifespan
    )
    
    # Add middleware
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    
    if settings.debug:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    
    # Add request timing middleware
    @app.middleware("http")
    async def add_process_time_header(request: Request, call_next):
        start_time = time.time()
        response = await call_next(request)
        process_time = time.time() - start_time
        
        # Record metrics
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=request.url.path,
            status=response.status_code
        ).inc()
        
        REQUEST_DURATION.labels(
            method=request.method,
            endpoint=request.url.path
        ).observe(process_time)
        
        response.headers["X-Process-Time"] = str(process_time)
        return response
    
    # Include routers
    app.include_router(health.router, prefix="/api/v1", tags=["health"])
    app.include_router(events.router, prefix="/api/v1", tags=["events"])
    app.include_router(subscriptions.router, prefix="/api/v1", tags=["subscriptions"])
    app.include_router(admin.router, prefix="/api/v1/admin", tags=["admin"])
    
    # Metrics endpoint
    @app.get("/metrics")
    async def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
    
    # Root endpoint
    @app.get("/")
    async def root() -> Dict[str, Any]:
        return {
            "name": "DOME Interchain Event Distributor",
            "version": "1.0.0",
            "status": "running",
            "environment": settings.environment
        }
    
    return app


# Create app instance
app = create_app()