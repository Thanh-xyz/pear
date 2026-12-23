"""AP574: independently reconcile saved presentation, not merely replay logic."""
from copy import deepcopy
from pathlib import Path

import nbformat
import pandas as pd
import pytest

from examples.cache_error_amplification_offline import run_replay


PATH = Path('notebooks/cache_error_amplification_offline.ipynb')


def saved_artifacts():
    nb = nbformat.read(PATH, as_version=4)
    nbformat.validate(nb)
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in code)
    outputs = [o for c in code for o in c.get('outputs', [])]
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
    artifacts = {}
    for output in outputs:
        data = output.get('data', {})
        payload = data.get('application/json', {})
        if payload.get('contract') == 'AP574':
            assert payload['name'] not in artifacts
            artifacts[payload['name']] = dict(data)
    return artifacts


def validate_saved(artifacts, replay):
    assert set(artifacts) == {'summary', 'attribution', 'repair_ledger', 'figure'}
    for name in ('summary', 'attribution', 'repair_ledger'):
        data = artifacts[name]
        payload = data['application/json']
        assert payload['fixture_sha256'] == replay['fixture_sha256']
        assert payload['seed'] == replay['seed']
        assert payload['assumptions'] == replay['assumptions']
        expected = replay[name] if name != 'repair_ledger' else [
            r for r in replay['ledger'] if r['scenario'] == 'high_reuse_repaired']
        assert payload['rows'] == expected
        assert data['text/html'] == pd.DataFrame(expected).to_html(index=False, na_rep='null')
    # Verify actual plotted artists, not a manually authored description.
    plot = artifacts['figure']['application/json']
    assert plot['fixture_sha256'] == replay['fixture_sha256']
    columns = ['wrong_entry_versions_inserted', 'wrong_replay_hits', 'total_wrong_requests']
    assert plot['legend'] == columns
    assert plot['scenarios'] == [r['scenario'] for r in replay['summary']]
    assert plot['heights'] == [[r[k] for r in replay['summary']] for k in columns]
    assert plot['xlabel'] == 'Synthetic schedule'
    assert plot['ylabel'] == 'Count (sources or requests; see legend)'
    assert plot['title'] == 'One source incident can affect multiple requests'
    assert plot['ymin'] == 0
    assert plot['hit_rate_is_correctness'] is False
    assert plot['amplification_denominator'] == replay['assumptions']['amplification_denominator']


def test_saved_tables_figure_and_repair_ledger():
    replay = run_replay()
    validate_saved(saved_artifacts(), replay)
    rows = saved_artifacts()['repair_ledger']['application/json']['rows']
    assert len(rows) == 8
    assert len({r['request_id'] for r in rows}) == 8
    summed = [r for r in rows if r['origin_entry_id'] == 'sum']
    assert [r['entry_version'] for r in summed] == [1, 1, 1, 2, 2, 2]
    assert [r['origin_event_id'] for r in summed] == [
        'high_reuse_repaired:source-0'] * 3 + ['high_reuse_repaired:repair'] * 3
    assert all(r['origin_request_id'] is None for r in summed[3:])
    assert all(r['review_status'] == 'not_reviewed' for r in rows)
    clean = replay['summary'][-1]
    assert clean['amplification_total_per_wrong_version'] is None
    assert clean['replay_hits_per_wrong_version'] is None


@pytest.mark.parametrize('mutation', ['scenario', 'denominator', 'null', 'html', 'legend', 'bars', 'repair'])
def test_corrupted_saved_output_is_rejected(mutation):
    artifacts = deepcopy(saved_artifacts())
    summary = artifacts['summary']['application/json']
    if mutation == 'scenario':
        summary['rows'][0]['scenario'], summary['rows'][1]['scenario'] = (
            summary['rows'][1]['scenario'], summary['rows'][0]['scenario'])
    elif mutation == 'denominator':
        summary['assumptions']['amplification_denominator'] = 'all requests'
    elif mutation == 'null':
        summary['rows'][-1]['amplification_total_per_wrong_version'] = 0
    elif mutation == 'html':
        artifacts['summary']['text/html'] = artifacts['summary']['text/html'].replace('low_reuse', 'high_reuse')
    elif mutation == 'legend':
        artifacts['figure']['application/json']['legend'][0] = 'correctness'
    elif mutation == 'bars':
        artifacts['figure']['application/json']['heights'][0][0] = 8
    else:
        artifacts['repair_ledger']['application/json']['rows'][3]['entry_version'] = 1
    with pytest.raises(AssertionError):
        validate_saved(artifacts, run_replay())
