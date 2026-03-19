from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
import logging
import os
import sys
import json
import time
import uuid
from contextlib import asynccontextmanager

from app.api.routes_auth import router as auth_router
from app.core.otel import init_otel


logger = logging.getLogger(__name__)



# =========================================================
# JSON Formatter
# =========================================================

class JsonFormatter(logging.Formatter):
    def format(self, record):
        log = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        if hasattr(record, "extra"):
            log.update(record.extra)

        if record.exc_info:
            log["exception"] = self.formatException(record.exc_info)

        return json.dumps(log)


# =========================================================
# Lifespan — configure logging only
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

    logger.info("Auth service startup complete")

    yield


# =========================================================
# Create app
# =========================================================

app = FastAPI(
    title="Shortly Auth Service",
    lifespan=lifespan,
)


# =========================================================
# Request ID Middleware
# =========================================================


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())

    request.state.request_id = request_id

    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id

    return response



# =========================================================
# OpenTelemetry — must run before startup
# =========================================================

init_otel(app)


# =========================================================
# Request Logging Middleware (🔥 production gold)
# =========================================================
import time

@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    start = time.perf_counter()

    response = await call_next(request)

    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    request_id = getattr(request.state, "request_id", None)

    logger.info(
        f"HTTP {request.method} {request.url.path} -> {response.status_code} ({duration_ms} ms)",
        extra={
            "extra": {
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": duration_ms,
                "client": request.client.host if request.client else None,
            }
        },
    )

    return response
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
# Routes
# =========================================================

@app.get("/")
def root():
    return {"message": "Shortly Auth Service is running"}


@app.get("/health")
def health():
    return {"status": "ok"}


# =========================================================
# Routers
# =========================================================

app.include_router(auth_router)