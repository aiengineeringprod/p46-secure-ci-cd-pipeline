"""OpenTelemetry spans and Prometheus metrics. Labels never carry evidence content or caller identities."""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter

tracer = trace.get_tracer("p46-secure-ci-cd-pipeline", "1.0.0")

http_requests = Counter("p46_http_requests", "HTTP requests by route template and status", ["route", "status"])
gate_results = Counter("p46_gate_results", "Gate check results by gate and status", ["gate", "status"])
policy_decisions = Counter("p46_policy_decisions", "Policy decisions by profile and outcome", ["profile", "decision"])
deploy_attempts = Counter("p46_deploy_attempts", "Deploy attempts by outcome", ["outcome"])
unknown_outcomes = Counter("p46_unknown_outcomes", "Deploys whose remote outcome is unknown", ["operation"])
read_retries = Counter("p46_read_retries", "Bounded retries of dependency reads")
idempotent_replays = Counter("p46_idempotent_replays", "Requests answered from an idempotency record")


def configure_tracing() -> TracerProvider:
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    provider = TracerProvider(resource=Resource.create({"service.name": "p46-secure-ci-cd-pipeline"}))
    if trace.get_tracer_provider().__class__.__name__ == "ProxyTracerProvider":
        trace.set_tracer_provider(provider)
    if not endpoint:
        return provider
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces")))
    return provider
