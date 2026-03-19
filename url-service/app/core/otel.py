import os
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource, SERVICE_NAME
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

from app.db.database import engine


def _parse_endpoint(endpoint: str) -> tuple[str, bool]:
    """Return (host:port, insecure_bool) for OTLP gRPC exporter.
    Accepts values like `http://otel-collector:4317` or `otel-collector:4317` or `https://...`.
    """
    if not endpoint:
        return "otel-collector:4317", True

    ep = endpoint
    insecure = False
    if ep.startswith("http://"):
        ep = ep[len("http://"):]
        insecure = True
    elif ep.startswith("https://"):
        ep = ep[len("https://"):]
        insecure = False

    return ep, insecure


def init_otel(app=None):
    endpoint_raw = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317")
    ep, insecure = _parse_endpoint(endpoint_raw)

    service_name = os.getenv("NEW_RELIC_APP_NAME", os.getenv("OTEL_SERVICE_NAME", "url-service"))

    resource = Resource.create({SERVICE_NAME: service_name})
    provider = TracerProvider(resource=resource)

    exporter = OTLPSpanExporter(endpoint=ep, insecure=insecure)
    provider.add_span_processor(BatchSpanProcessor(exporter))

    trace.set_tracer_provider(provider)

    # instrument FastAPI app and SQLAlchemy engine if provided
    if app is not None:
        try:
            FastAPIInstrumentor.instrument_app(app)
        except Exception:
            pass

    try:
        SQLAlchemyInstrumentor().instrument(engine=engine)
    except Exception:
        # best-effort
        pass

    # Optional: install a logs pipeline (best-effort). This uses experimental SDK APIs
    try:
        # Lazy-import logs SDK components (may not be available in older packages)
        from opentelemetry.sdk._logs import LoggerProvider, set_logger_provider
        from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
        from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
        import logging

        lp = LoggerProvider(resource=resource)
        log_exporter = OTLPLogExporter(endpoint=ep, insecure=insecure)
        lp.add_log_record_processor(BatchLogRecordProcessor(log_exporter))
        set_logger_provider(lp)

        # Attach a handler to Python logging so standard logs are captured
        try:
            from opentelemetry.sdk._logs import LoggingHandler
            handler = LoggingHandler(level=logging.NOTSET)
            logging.getLogger().addHandler(handler)
        except Exception:
            # try instrumentation helper as fallback
            try:
                from opentelemetry.instrumentation.logging import LoggingInstrumentor
                LoggingInstrumentor().instrument(set_logging_format=True)
            except Exception:
                # best-effort, don't crash if handler not available
                pass
    except Exception:
        # logs SDK not available or failed to initialize; continue silently
        pass
