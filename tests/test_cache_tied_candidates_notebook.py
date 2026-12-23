"""AP432: saved Run All output and presentation agree with unchanged AP347."""
from pathlib import Path
import json

import nbformat
import pytest

from examples.cache_tied_candidates_offline import run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_tied_candidates_offline.ipynb'


def test_saved_run_all_matches_harness_and_controls():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in cells)
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    texts = ''.join(o.get('text', '') for o in outputs if o.output_type == 'stream')
    line = next(t for t in texts.splitlines() if t.startswith('AP432_RESULT_JSON='))
    payload = json.loads(line.split('=', 1)[1])
    expected = run_example()
    for field in ('fixture_sha256', 'observations', 'rows'):
        assert payload[field] == expected[field]
    assert len(payload['observations']) == 18
    assert len(payload['exact_control']) == 6
    for row in payload['exact_control']:
        assert row['hit'] and row['match_type'] == 'exact'
        assert row['answer'] == '11' and row['selected_entry'] == 'sum'
        assert row['similarity'] == pytest.approx(1.0)
    tied = [r for r in payload['observations'] if r['case'] == 'conflicting_tie']
    for theta in (0.9, 0.95, 1.0):
        rows = [r for r in tied if r['theta'] == theta]
        assert len({tuple(r['insertion_order']) for r in rows}) == 2
        # Record observed winners; do not mandate a platform-specific tie break.
        assert all(r['similarity'] == pytest.approx(1.0) for r in rows)
    assert sum('image/png' in o.get('data', {}) for o in outputs) >= 1
    assert any('text/html' in o.get('data', {}) for o in outputs)


def test_view_reuses_harness_and_documents_limits():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    prose = '\n'.join(c.source for c in nb.cells if c.cell_type == 'markdown')
    assert 'harness.run_example()' in code
    assert 'harness.reference_abstain(' in code
    assert 'seed=None' in code and 'harness_sha256' in code and 'cache_sha256' in code
    for term in ('not_reviewed', '100-pair', 'not tuned', 'dimensionless', 'not independent'):
        assert term in prose
    assert 'set_ylim(0,' in code and 'set_ylabel' in code and 'ax.legend' in code
