"""Offline probes shared by CLI and Notebook28; no live execution option."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import requests

from src.auxiliary_http import AuxiliaryHttpClient
from src.run_limits import RunLimitExceeded, RunLimits

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/auxiliary_http_accounting.json"


def run_offline_audit():
    fixture = json.loads(FIXTURE.read_text())
    scenarios = []
    with tempfile.TemporaryDirectory(prefix="aux-http-offline-") as tmp:
        for name, native, total_cap, aux_cap, routes, timeout in (
            ("explicit_HEAD_GET", 0, 2, 2, ["ollama_heartbeat", "ollama_ps"], False),
            ("train40_cap_regression", fixture["native_http_spent"], fixture["total_http_cap"],
             fixture["auxiliary_http_cap"], fixture["routes"], False),
            ("timeout_retains_spend", 0, 3, 3, ["ollama_heartbeat", "ollama_ps"], True),
        ):
            budget = RunLimits(max_requests=total_cap, max_seconds=60,
                               max_output_tokens=1, max_cost_usd=0)
            for _ in range(native):
                budget.reserve()  # Synthetic native allocation, no HTTP.
            journal = Path(tmp) / (name + ".jsonl")
            sent, blocked = [], []

            def send(session, method, url, **kwargs):
                events = [json.loads(line) for line in journal.read_text().splitlines()]
                assert events[-1]["event"] == "DISPATCH"
                assert kwargs["allow_redirects"] is False
                sent.append(method)
                if timeout:
                    raise requests.Timeout("offline-timeout-sentinel")
                response = requests.Response()
                response.status_code = 200
                response._content = b'{"models": []}'
                response._content_consumed = True
                return response

            with patch.object(requests.Session, "request", send):
                with AuxiliaryHttpClient(budget, max_requests=aux_cap, journal=journal) as http:
                    for route in routes:
                        try:
                            http.request(route).close()
                        except (RunLimitExceeded, requests.Timeout):
                            blocked.append(route)
                    snapshot = http.snapshot()
            events = [json.loads(line) for line in journal.read_text().splitlines()]
            # Keep probe output deterministic for CLI/notebook parity. Runtime
            # elapsed time is still retained in the actual temporary journal.
            for event in events:
                if "shared_limits" in event:
                    event["shared_limits"].pop("elapsed_s", None)
            if name == "explicit_HEAD_GET":
                assert sent == ["HEAD", "GET"] and snapshot["auxiliary_attempts"] == 2
            elif name == "train40_cap_regression":
                assert sent == fixture["expected_methods_sent"]
                assert blocked == [fixture["expected_blocked_route"]]
                assert budget.snapshot()["requests"] == fixture["total_http_cap"]
            else:
                assert sent == ["HEAD"] and budget.snapshot()["requests"] == 1
            scenarios.append(dict(scenario=name, status="PASS", native_reserved=native,
                                  mock_http_sent=len(sent), sent_methods=sent,
                                  auxiliary_spent=snapshot["auxiliary_attempts"],
                                  shared_spent=budget.snapshot()["requests"],
                                  total_http_cap=total_cap, blocked_routes=blocked,
                                  journal_events=events, stop_reason=snapshot["stop_reason"]))
    return dict(status="PASS_OFFLINE_GUARD_PROBES", scenarios=scenarios,
                actual_network_requests=0, model_generations=0,
                historical_actual_http=fixture["historical_actual_http"],
                historical_status=fixture["historical_status"], automatic_resume=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        raise ValueError("Refusing to overwrite offline audit")
    result = run_offline_audit()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({k: v for k, v in result.items() if k != "scenarios"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
