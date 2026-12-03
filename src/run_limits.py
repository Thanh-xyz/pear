"""Per-process admission limits; reservations survive failed/unknown requests.

The deadline stops admission and bounds transport timeouts. An in-flight provider
request is not cancellable here; this is not a guarantee about provider billing.
"""
from __future__ import annotations

import math
import threading
import time


class RunLimitExceeded(RuntimeError):
    pass


class RunLimits:
    def __init__(self, *, max_requests: int, max_seconds: float,
                 max_output_tokens: int, max_cost_usd: float):
        for name, value in (("max_requests", max_requests),
                            ("max_output_tokens", max_output_tokens)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if not math.isfinite(max_seconds) or max_seconds <= 0:
            raise ValueError("max_seconds must be finite and positive")
        if not math.isfinite(max_cost_usd) or max_cost_usd < 0:
            raise ValueError("max_cost_usd must be finite and nonnegative")
        self.max_requests = max_requests
        self.max_seconds = max_seconds
        self.max_output_tokens = max_output_tokens
        self.max_cost_usd = max_cost_usd
        self.started = time.monotonic()
        self.requests = self.output_tokens_reserved = 0
        self.cost_reserved_usd = self.known_cost_usd = 0.0
        self.unknown_usage_attempts = 0
        self.stop_reason = None
        self._lock = threading.Lock()

    def remaining_seconds(self):
        return max(0.0, self.max_seconds - (time.monotonic() - self.started))

    def check(self):
        with self._lock:
            if self.stop_reason:
                raise RunLimitExceeded(self.stop_reason)
            if self.remaining_seconds() <= 0:
                self.stop_reason = "deadline"
                raise RunLimitExceeded(self.stop_reason)

    def reserve(self, *, output_tokens=0, cost_usd=0.0):
        """Consume a request slot and retain its worst-case token/USD reserve."""
        if (isinstance(output_tokens, bool) or not isinstance(output_tokens, int)
                or output_tokens < 0 or cost_usd is None
                or not math.isfinite(cost_usd) or cost_usd < 0):
            raise ValueError("A finite nonnegative reservation is required")
        with self._lock:
            reason = self.stop_reason
            if not reason and self.remaining_seconds() <= 0:
                reason = "deadline"
            if not reason and self.requests >= self.max_requests:
                reason = "request_limit"
            if not reason and self.output_tokens_reserved + output_tokens > self.max_output_tokens:
                reason = "output_token_limit"
            if not reason and self.cost_reserved_usd + cost_usd > self.max_cost_usd + 1e-12:
                reason = "cost_limit"
            if reason:
                self.stop_reason = reason
                raise RunLimitExceeded(reason)
            self.requests += 1
            self.output_tokens_reserved += output_tokens
            self.cost_reserved_usd += cost_usd

    def record(self, cost_usd, *, reserved_cost_usd, output_tokens=None, output_cap=None):
        with self._lock:
            if cost_usd is None:
                self.unknown_usage_attempts += 1
            elif not math.isfinite(cost_usd) or cost_usd < 0:
                self.stop_reason = "invalid_usage"
                self.unknown_usage_attempts += 1
            else:
                self.known_cost_usd += cost_usd
                if cost_usd > reserved_cost_usd + 1e-12:
                    self.stop_reason = "provider_exceeded_cost_reservation"
            if output_tokens is not None and output_cap is not None and output_tokens > output_cap:
                self.stop_reason = "provider_exceeded_output_cap"

    def sleep(self, seconds):
        self.check()
        if seconds >= self.remaining_seconds():
            with self._lock:
                self.stop_reason = "deadline"
            raise RunLimitExceeded("deadline")
        time.sleep(seconds)
        self.check()

    def snapshot(self):
        with self._lock:
            return dict(max_requests=self.max_requests, max_seconds=self.max_seconds,
                        max_output_tokens=self.max_output_tokens, max_cost_usd=self.max_cost_usd,
                        requests=self.requests, output_tokens_reserved=self.output_tokens_reserved,
                        cost_reserved_usd=self.cost_reserved_usd,
                        known_cost_usd=self.known_cost_usd,
                        cost_usd=None if self.unknown_usage_attempts else self.known_cost_usd,
                        unknown_usage_attempts=self.unknown_usage_attempts,
                        elapsed_s=round(time.monotonic() - self.started, 3),
                        stop_reason=self.stop_reason,
                        scope="one process invocation; reservations include retries",
                        deadline_semantics="admission deadline; in-flight calls may finish later")


def add_limit_arguments(parser):
    parser.add_argument("--max-requests", type=int,
                        help="Total generation/token-count HTTP attempts in this invocation")
    parser.add_argument("--deadline-seconds", type=float)
    parser.add_argument("--max-total-output-tokens", type=int,
                        help="Sum of output caps reserved for all generation attempts")
    parser.add_argument("--max-cost-usd", type=float)
    parser.add_argument("--max-retries", type=int, default=0)
    parser.add_argument("--max-output-tokens", type=int)
    parser.add_argument("--request-timeout-seconds", type=float)
    parser.add_argument("--price-in", type=float, help="Verified USD per million input tokens")
    parser.add_argument("--price-out", type=float, help="Verified USD per million output tokens")
    parser.add_argument("--price-source", help="Source/date for the supplied price pair")


def limits_from_args(args):
    if any(getattr(args, name) is None for name in
           ("max_requests", "deadline_seconds", "max_total_output_tokens", "max_cost_usd")):
        raise ValueError("Live runs require --max-requests, --deadline-seconds, "
                         "--max-total-output-tokens and --max-cost-usd")
    if args.max_retries < 0:
        raise ValueError("--max-retries must be nonnegative")
    if args.max_output_tokens is not None and args.max_output_tokens < 1:
        raise ValueError("--max-output-tokens must be positive")
    if args.request_timeout_seconds is not None and (
            not math.isfinite(args.request_timeout_seconds) or args.request_timeout_seconds <= 0):
        raise ValueError("--request-timeout-seconds must be finite and positive")
    for price in (args.price_in, args.price_out):
        if price is not None and (not math.isfinite(price) or price < 0):
            raise ValueError("Prices must be finite and nonnegative")
    return RunLimits(max_requests=args.max_requests, max_seconds=args.deadline_seconds,
                     max_output_tokens=args.max_total_output_tokens, max_cost_usd=args.max_cost_usd)


def configure_bounded_client(client, args):
    """Use invocation-specific settings without changing cached/global config."""
    client.cfg = dict(client.cfg)
    if client.provider != "ollama":
        if args.price_in is None or args.price_out is None or not args.price_source:
            raise ValueError("Paid runs require explicit --price-in, --price-out and --price-source")
        client.cfg.update(price_in=args.price_in, price_out=args.price_out)
    return dict(max_retries=args.max_retries,
                **({"max_output_tokens": args.max_output_tokens} if args.max_output_tokens else {}),
                **({"request_timeout_s": args.request_timeout_seconds}
                   if args.request_timeout_seconds else {}))
