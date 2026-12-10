from __future__ import annotations

from prometheus_client import Counter, Histogram

HTTP_REQUESTS = Counter(
    "marico_http_requests_total",
    "HTTP requests by method, route and status.",
    ["method", "path", "status"],
)
HTTP_LATENCY = Histogram(
    "marico_http_request_duration_seconds",
    "HTTP request latency by method and route.",
    ["method", "path"],
)
TOOL_CALLS = Counter(
    "marico_voice_tool_calls_total",
    "Voice tool calls by tool name and outcome.",
    ["tool", "outcome"],
)
PROVIDER_ERRORS = Counter(
    "marico_voice_provider_errors_total",
    "Voice provider errors by provider stage.",
    ["stage"],
)
