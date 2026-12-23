"""AP260 offline presentation, independent oracle and cached-filter regression."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/86_llm_example_overlap_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_run_all(executed):
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
    assert any('text/html' in o.get('data', {}) for o in outputs)
    assert all(c.execution_count is not None for c in executed.cells if c.cell_type == 'code')
    assert 'not_reviewed' in json.dumps(outputs)


@pytest.fixture
def namespace(monkeypatch):
    import eval.llm_example_overlap as helper
    calls = []
    original = helper.validate_example_overlap

    def spy(**kwargs):
        before = deepcopy(kwargs)
        result = original(**kwargs)
        assert kwargs == before
        calls.append(result)
        return result

    def blocked(*args, **kwargs):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(helper, 'validate_example_overlap', spy)
    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket, 'getaddrinfo', blocked)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    return ns


def test_independent_oracle(namespace):
    ns = namespace
    reports = ns['cached']
    assert {k: r['n_findings'] for k, r in reports.items()} == {
        'clean': 0, 'id': 1, 'question': 1, 'group': 1, 'combined': 5,
        'invalid_evaluation': 1, 'invalid_provenance': 1, 'empty_scope': 0, 'unknown_groups': 0}
    assert ns['finding_table']['code'].value_counts().to_dict() == {
        'question_overlap': 3, 'group_overlap': 3, 'id_overlap': 2,
        'invalid_evaluation_id': 1, 'example_provenance_failed': 1}
    combined = ns['summary'].set_index('scenario').loc['combined']
    assert (combined.n_findings, combined.n_known_example_ids, combined.n_known_evaluation_ids) == (5, 1, 2)
    assert reports['clean']['provenance']['difficulty_distribution'] == {'easy': 2, 'medium': 2, 'hard': 2}
    assert reports['unknown_groups']['group_coverage'] == {'n_examples_with_group': 0, 'n_evaluation_with_group': 0}
    for name in ('invalid_evaluation', 'invalid_provenance'):
        assert reports[name]['status'] == 'FAIL' and not reports[name]['overlap_checked']
    assert reports['empty_scope']['n_evaluation_records'] == 0
    assert ns['provenance_findings']['code'].tolist() == ['missing_or_invalid_snapshot_sha256']
    assert ns['fixture_sha256'] == ns['digest'](ns['scenarios'])
    for name, payload in ns['scenarios'].items():
        if name != 'invalid_provenance':
            assert payload['snapshot']['sha256'] == ns['digest'](payload['records'])
        assert all(isinstance(e['id'], str) for e in payload['examples'])
    assert set(ns['finding_table']['review_status']) == {'not_reviewed'}


@pytest.mark.parametrize('filters,count', [({}, 10), ({'finding_kind': 'id_overlap'}, 2),
    ({'record_id': '000'}, 8), ({'scenario': 'combined'}, 5),
    ({'scenario': 'combined', 'finding_kind': 'question_overlap', 'record_id': '011'}, 1),
    ({'record_id': '0'}, 0), ({'finding_kind': ''}, 0), ({'scenario': 'clean'}, 0)])
def test_filters_no_reaudit_or_mutation(namespace, filters, count):
    ns = namespace
    before = deepcopy(ns['scenarios']), deepcopy(ns['cached']), ns['finding_table'].copy(deep=True)
    result = ns['filter_cached'](**filters)
    assert len(result) == count
    result['review_status'] = 'view-only'
    assert ns['scenarios'] == before[0] and ns['cached'] == before[1]
    assert ns['finding_table'].equals(before[2])
    assert len(ns['_calls']) == 9


def test_unexpected_exception_propagates(monkeypatch):
    import eval.llm_example_overlap as helper
    import runpy

    def fail(**kwargs):
        raise RuntimeError('unexpected sentinel')

    monkeypatch.setattr(helper, 'validate_example_overlap', fail)
    with pytest.raises(RuntimeError, match='unexpected sentinel'):
        runpy.run_path(str(ROOT / 'notebooks/llm_example_overlap_offline.py'))
