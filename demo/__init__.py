"""Public interface for the offline-testable math tutor demo."""

from .app import (
    DEMO_QUESTIONS,
    ProxyDemoClient,
    build_demo,
    format_metrics_markdown,
    format_stats_markdown,
    format_tier_badge,
    format_trace_markdown,
)

__all__ = [
    "DEMO_QUESTIONS",
    "ProxyDemoClient",
    "build_demo",
    "format_metrics_markdown",
    "format_stats_markdown",
    "format_tier_badge",
    "format_trace_markdown",
]
