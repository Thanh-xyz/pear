"""The AP9408 snapshot's only expected replay drift is wall-clock latency."""

import json

import pandas as pd
import pytest

from scripts import val_router_diagnostics as diag


LATENCY_COLUMNS = {'cpu_p50_ms', 'cpu_p95_ms'}


@pytest.mark.skipif(not all(p.exists() for p in (diag.EXPORT, diag.PLAN, diag.DATASET,
                                                diag.TRAIN, diag.BGE, diag.OUTPUT)),
                    reason='Pinned offline assets absent')
def test_real_replay_changes_latency_only(tmp_path):
    reference_manifest = json.loads((diag.OUTPUT / 'manifest.json').read_text())
    baseline = pd.read_csv(diag.OUTPUT / 'routers.csv')
    out = tmp_path / 'diagnostics'
    diag.run(out)
    current = pd.read_csv(out / 'routers.csv')

    assert reference_manifest['output_sha256']['routers.csv'] == diag.digest(diag.OUTPUT / 'routers.csv')
    assert set(baseline.columns) == set(current.columns)
    non_latency = [column for column in baseline.columns if column not in LATENCY_COLUMNS]
    pd.testing.assert_frame_equal(baseline[non_latency], current[non_latency], check_dtype=False)
