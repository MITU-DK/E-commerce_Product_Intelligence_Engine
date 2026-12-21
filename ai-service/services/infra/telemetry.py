"""Bounded metric labels and opt-in distributed traces without query bodies."""

import logging
import os
from contextvars import ContextVar
from time import perf_counter

from fastapi import Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Histogram, generate_latest, multiprocess
from opentelemetry import propagate, trace

request_id = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    """Stamp every log line with the ID the gateway assigned, so one request can be followed across services."""

    def filter(self, record):
        record.request_id = request_id.get()
        return True


def configure_logging():
    handler = logging.StreamHandler()
    handler.addFilter(RequestIdFilter())
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)


def registry():
    """With several worker processes each one keeps its own counts; merge them from the shared directory."""
    if os.getenv("PROMETHEUS_MULTIPROC_DIR"):
        merged = CollectorRegistry()
        multiprocess.MultiProcessCollector(merged)
        return merged
    return None


LATENCY = Histogram(
    "facet_request_seconds",
    "Search service latency",
    ["route", "status"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60),
)


def attach(app):
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provider = TracerProvider()
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(provider)
    tracer = trace.get_tracer("facet")
    paths = set(app.openapi()["paths"])

    @app.middleware("http")
    async def observe(request, call_next):
        path = request.url.path
        incoming = request.headers.get("x-request-id", "")
        token = request_id.set(incoming if 8 <= len(incoming) <= 64 else "-")
        if path in ("/metrics", "/health", "/ready"):
            request_id.reset(token)
            return await call_next(request)
        path = path if path in paths else "other"
        start = perf_counter()
        status = 500
        with tracer.start_as_current_span(
            path,
            context=propagate.extract(request.headers),
            kind=trace.SpanKind.SERVER,
            record_exception=False,
        ):
            try:
                response = await call_next(request)
                status = response.status_code
                if request_id.get() != "-":
                    response.headers["X-Request-Id"] = request_id.get()
                return response
            finally:
                request_id.reset(token)
                trace.get_current_span().set_attribute("http.response.status_code", status)
                LATENCY.labels(path, str(status)).observe(perf_counter() - start)

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(registry()), headers={"Content-Type": CONTENT_TYPE_LATEST})
