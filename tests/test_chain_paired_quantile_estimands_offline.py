"""AP517: synthetic only; network is forbidden throughout each test."""
import socket

import numpy as np
import pytest

from examples.chain_paired_quantile_estimands_offline import analyze, fixed_fixture, run_example


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("network forbidden in AP517")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


def test_reference_two_non_equivalent_estimands_and_group_bootstrap():
    records, manifest = fixed_fixture()
    result = analyze(records, manifest, n_bootstrap=79, seed=17)
    assert (result["n_questions"], result["n_groups"]) == (8, 4)
    assert result["q95_a_ms"] == 1000
    assert result["q95_b_ms"] == pytest.approx(685)
    assert result["delta_quantiles_ms"] == pytest.approx(-315)
    assert result["quantile_deltas_ms"] == pytest.approx(585)
    # Independent reference explicitly materializes each cluster and both sides.
    a = np.array([100, 100, 100, 100, 100, 100, 1000, 1000])
    b = np.array([1000, 100, 100, 100, 100, 100, 100, 100])
    clusters = [[0, 1, 2], [3, 4], [5, 6], [7]]
    rng, draws = np.random.default_rng(17), []
    for _ in range(79):
        ix = [i for group in rng.integers(0, 4, 4) for i in clusters[group]]
        draws.append(np.percentile(b[ix], 95, method="linear") -
                     np.percentile(a[ix], 95, method="linear"))
    assert result["bootstrap_draws_ms"] == pytest.approx(draws)
    assert result["delta_quantiles_ci95_ms"] == pytest.approx(np.quantile(draws, [.025, .975]))


def test_seed_and_row_permutation_invariance():
    records, manifest = fixed_fixture()
    result = analyze(records, manifest, n_bootstrap=51)
    assert result == analyze(records[::-1], manifest[::-1], n_bootstrap=51)
    assert result == analyze(records, manifest, n_bootstrap=51)
    assert result["bootstrap_draws_ms"] != analyze(records, manifest, n_bootstrap=51, seed=518)["bootstrap_draws_ms"]


def test_identical_latency_zero_and_all_configs():
    records, manifest = fixed_fixture()
    baseline = {r["id"]: r["latency_s"] for r in records if r["config"] == "C0"}
    for row in records:
        row["latency_s"] = baseline[row["id"]]
    r = analyze(records, manifest)
    assert r["delta_quantiles_ms"] == r["quantile_deltas_ms"] == 0
    assert r["delta_quantiles_ci95_ms"] == [0, 0]
    assert set(r["bootstrap_draws_ms"]) == {0}
    table = run_example()["table"]
    assert table["B"].tolist() == ["C1", "C2", "C2-mix"]


@pytest.mark.parametrize("kind", ["duplicate", "missing", "split", "mode", "blank_latency",
                                 "manifest_duplicate", "manifest_missing", "multi_scope"])
def test_reject_identity_scope_and_missingness(kind):
    records, manifest = fixed_fixture()
    if kind == "duplicate":
        records.append(dict(records[0]))
    elif kind == "missing":
        records.pop(0)
    elif kind in ("split", "mode"):
        records[0][kind] = "other" if kind == "split" else "hint"
    elif kind == "blank_latency":
        records[0]["latency_s"] = None
    elif kind == "manifest_duplicate":
        manifest.append(dict(manifest[0]))
    elif kind == "manifest_missing":
        manifest.pop(0)
    else:
        records.extend([dict(records[0], split="other"), dict(records[3], split="other")])
    with pytest.raises(ValueError):
        analyze(records, manifest, n_bootstrap=9)


@pytest.mark.parametrize("options", [{"seed": True}, {"seed": -1}, {"n_bootstrap": 0},
                                     {"n_bootstrap": True}])
def test_invalid_options(options):
    with pytest.raises(ValueError):
        analyze(*fixed_fixture(), **options)


def test_network_guard_is_active():
    with pytest.raises(AssertionError, match="network forbidden"):
        socket.create_connection(("example.invalid", 443))
