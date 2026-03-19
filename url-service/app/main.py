from fastapi import FastAPI, Request
from contextlib import asynccontextmanager
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.core.otel import init_otel
from app.api.routes_links import router as links_router
from app.api.routes_redirect import router as redirect_router
from app.core.rate_limiter import limiter
from app.core.auth_middleware import AuthContextMiddleware

from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from prometheus_fastapi_instrumentator import Instrumentator

import logging
import os
import sys
import json
import time
import uuid


logger = logging.getLogger(__name__)


# =========================================================
# JSON Formatter
# =========================================================

from opentelemetry import trace


class JsonFormatter(logging.Formatter):
    def format(self, record):
        log = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Structured fields
        for key in (
            "request_id",
            "method",
            "path",
            "status",
            "duration_ms",
            "client",
        ):
            if hasattr(record, key):
                log[key] = getattr(record, key)

        # 🔥 Inject OTEL trace context
        span = trace.get_current_span()
        span_context = span.get_span_context()

        if span_context and span_context.is_valid:
            log["trace_id"] = format(span_context.trace_id, "032x")
            log["span_id"] = format(span_context.span_id, "016x")

        if record.exc_info:
            log["exception"] = self.formatException(record.exc_info)

        return json.dumps(log)

# =========================================================
# Lifespan — logging setup
# =========================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    logging.basicConfig(
        level=log_level,
        handlers=[handler],
        force=True,
    )

    # 🔥 Silence framework logs
    for name in (
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
        "fastapi",
        "starlette",
    ):
        log = logging.getLogger(name)
        log.handlers.clear()
        log.propagate = True

    logger.info("URL service startup complete")

    yield


# =========================================================
# Create app
# =========================================================

app = FastAPI(
    title="Shortly URL Service",
    lifespan=lifespan,
)


# =========================================================
# OpenTelemetry (must be BEFORE startup)
# =========================================================

init_otel(app)


# =========================================================
# Prometheus metrics
# =========================================================

Instrumentator().instrument(app).expose(app)


# =========================================================
# CORS
# =========================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://100.83.168.130:5173",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =========================================================
# Rate limiting + auth context
# =========================================================

app.state.limiter = limiter
app.add_middleware(AuthContextMiddleware)
app.add_middleware(SlowAPIMiddleware)


@app.exception_handler(RateLimitExceeded)
def rate_limit_handler(request, exc):
    return JSONResponse(
        status_code=429,
        content={"detail": "Too many requests. Slow down."},
    )


# =========================================================
# Request logging middleware (WITH request_id)
# =========================================================

@app.middleware("http")
async def request_logging(request: Request, call_next):
    request_id = str(uuid.uuid4())
    start_time = time.perf_counter()

    try:
        response = await call_next(request)
        status = response.status_code

    except Exception:
        duration_ms = (time.perf_counter() - start_time) * 1000

        logger.exception(
            "Unhandled exception",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
            },
        )

        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    duration_ms = (time.perf_counter() - start_time) * 1000

    logger.info(
        "HTTP request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": status,
            "duration_ms": round(duration_ms, 2),
            "client": request.client.host if request.client else None,
        },
    )

    return response


# =========================================================
# Routes
# =========================================================

@app.get("/")
def root():
    return {"message": "URL Service is running"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/test500")
def boom():
    raise Exception("500")


# =========================================================
# Routers
# =========================================================

app.include_router(links_router)
app.include_router(redirect_router)