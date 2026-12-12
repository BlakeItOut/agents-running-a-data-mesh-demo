"""OpenTelemetry setup for the Open311 poller.

Configured only via standard OTEL_* environment variables. When
OTEL_EXPORTER_OTLP_ENDPOINT is unset, tracers/meters stay no-op so local
runs and tests need no collector.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from opentelemetry import metrics, trace
from opentelemetry.sdk.resources import Resource

_CONFIGURED = False
_LOG_FILTER_INSTALLED = False
_RECORD_FACTORY_INSTALLED = False

DEFAULT_SERVICE_NAME = "ingest.open311"

_old_record_factory = logging.getLogRecordFactory()


def _record_factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
    record = _old_record_factory(*args, **kwargs)
    if not hasattr(record, "otelTraceID"):
        record.otelTraceID = ""
    if not hasattr(record, "otelSpanID"):
        record.otelSpanID = ""
    return record


class TraceContextFilter(logging.Filter):
    """Inject otelTraceID / otelSpanID onto log records for correlation."""

    def filter(self, record: logging.LogRecord) -> bool:
        span = trace.get_current_span()
        ctx = span.get_span_context() if span is not None else None
        if ctx is not None and getattr(ctx, "is_valid", False):
            record.otelTraceID = format(ctx.trace_id, "032x")
            record.otelSpanID = format(ctx.span_id, "016x")
        else:
            record.otelTraceID = ""
            record.otelSpanID = ""
        return True


def _endpoint_configured() -> bool:
    return bool(os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip())


def service_name() -> str:
    return os.environ.get("OTEL_SERVICE_NAME", "").strip() or DEFAULT_SERVICE_NAME


def install_log_correlation(root: logging.Logger | None = None) -> None:
    global _LOG_FILTER_INSTALLED, _RECORD_FACTORY_INSTALLED
    if not _RECORD_FACTORY_INSTALLED:
        logging.setLogRecordFactory(_record_factory)
        _RECORD_FACTORY_INSTALLED = True
    if _LOG_FILTER_INSTALLED:
        return
    target = root or logging.getLogger()
    filt = TraceContextFilter()
    target.addFilter(filt)
    for handler in target.handlers:
        handler.addFilter(filt)
    _LOG_FILTER_INSTALLED = True


def configure(default_service_name: str = DEFAULT_SERVICE_NAME) -> None:
    """Configure OTLP exporters when an endpoint is present; else no-op."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    _CONFIGURED = True
    install_log_correlation()

    if not _endpoint_configured():
        return

    # Lazy imports so the no-endpoint path never loads exporters.
    from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    name = os.environ.get("OTEL_SERVICE_NAME", "").strip() or default_service_name
    resource = Resource.create({"service.name": name})

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(tracer_provider)

    reader = PeriodicExportingMetricReader(OTLPMetricExporter())
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[reader]))


def get_tracer(instrumentation_name: str = __name__) -> trace.Tracer:
    configure()
    return trace.get_tracer(instrumentation_name)


def get_meter(instrumentation_name: str = __name__) -> metrics.Meter:
    configure()
    return metrics.get_meter(instrumentation_name)


def poll_cycle_counter(meter: metrics.Meter | None = None) -> Any:
    m = meter or get_meter()
    return m.create_counter(
        "poll_cycles",
        unit="1",
        description="Number of Open311 poll cycles started",
    )


def records_emitted_counter(meter: metrics.Meter | None = None) -> Any:
    m = meter or get_meter()
    return m.create_counter(
        "records_emitted",
        unit="1",
        description="Number of Open311 records emitted to sinks",
    )
