import os
import logging

from opentelemetry import trace, _logs
from opentelemetry.sdk.resources import Resource, SERVICE_NAME

# Traces
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

# Logs (experimental)
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter

# Instrumentation
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

from app.db.database import engine


def init_otel(app=None):

    endpoint = os.getenv(
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "http://otel-collector:4317"
    )

    service_name = os.getenv("OTEL_SERVICE_NAME", "auth-service")

    resource = Resource.create({SERVICE_NAME: service_name})

    # ---------- TRACES ----------
    tracer_provider = TracerProvider(resource=resource)
    trace_exporter = OTLPSpanExporter(endpoint=endpoint, insecure=True)

    tracer_provider.add_span_processor(
        BatchSpanProcessor(trace_exporter)
    )

    trace.set_tracer_provider(tracer_provider)

    # ---------- LOGS ----------
    logger_provider = LoggerProvider(resource=resource)

    log_exporter = OTLPLogExporter(endpoint=endpoint, insecure=True)

    logger_provider.add_log_record_processor(
        BatchLogRecordProcessor(log_exporter)
    )

    _logs.set_logger_provider(logger_provider)

    # Attach handler to Python logging
    handler = LoggingHandler(
        level=logging.NOTSET,
        logger_provider=logger_provider
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    # Remove default handlers to avoid duplicates
    for h in root_logger.handlers[:]:
        root_logger.removeHandler(h)

    root_logger.addHandler(handler)

    # ---------- Instrument frameworks ----------
    if app:
        FastAPIInstrumentor.instrument_app(app)

    SQLAlchemyInstrumentor().instrument(engine=engine)