"""Bounded metric labels and opt-in distributed traces without query bodies."""

import os
from time import perf_counter
from fastapi import Response
from prometheus_client import CONTENT_TYPE_LATEST, Histogram, generate_latest
from opentelemetry import propagate, trace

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
        if path in ("/metrics", "/health"):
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
                return response
            finally:
                trace.get_current_span().set_attribute("http.response.status_code", status)
                LATENCY.labels(path, str(status)).observe(perf_counter() - start)

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})
