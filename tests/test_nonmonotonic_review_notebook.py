"""Synthetic UI regression; no real packet, model or network is required."""
import copy
from pathlib import Path
import socket

import nbformat
import pytest

from eval.nonmonotonic_review import payload_hash, validate_review_packet

NOTEBOOK = Path(__file__).resolve().parents[1] / 'notebooks/62_nonmonotonic_review_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(notebook)
    namespace = {'__name__': '__main__'}

    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden')

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket, 'create_connection', denied)
        patch.setattr(socket.socket, 'connect', denied)
        for cell in notebook.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), namespace)
    return namespace


def test_reference_counts_and_denominators(executed):
    ns = executed
    assert ns['counts'] == {'input_ids': 5, 'unique_case_ids': 3, 'pair_findings': 4}
    table = ns['overall'].set_index('pair')
    assert table.findings.tolist() == [1, 2, 1]
    assert table.original_denominator.tolist() == [2, 3, 3]
    assert table.rate.tolist() == pytest.approx([1 / 2, 2 / 3, 1 / 3])
    source = ns['summary_table']
    assert source.loc[source.source.eq('synthetic-zero'), 'findings'].tolist() == [0, 0, 0]
    unknown = source.loc[source.source.eq('synthetic-unknown')]
    assert unknown.original_denominator.tolist() == [0, 0, 0]
    assert unknown.rate.isna().all()
    assert ns['membership'].loc['0001', 'pair_findings_per_id'] == 2


def test_filters_retain_original_and_selected_denominators(executed):
    ns = executed
    view = ns['filter_view']('synthetic-A', 'local → pro')
    assert view['cases'].id.tolist() == ['0001']
    assert view['cases'].denominator.tolist() == [3]  # global, not filtered count
    assert view['selected_denominators'].original_denominator.tolist() == [1]
    assert view['original_denominators'].equals(ns['summary_table'])
    for kwargs in [dict(source='absent'), dict(pair='absent'), dict(source='synthetic-zero')]:
        empty = ns['filter_view'](**kwargs)
        assert empty['cases'].empty
        assert empty['original_denominators'].equals(ns['summary_table'])
    assert not ns['filter_view']('synthetic-zero')['selected_denominators'].empty
    view['cases'].iloc[0]['source_payload']['question'] = 'detached mutation'
    validate_review_packet(ns['packet'])


def test_hash_status_and_mutations(executed):
    ns = executed
    assert ns['fixture_sha256'] == payload_hash({'seed': 42, 'rows': ns['fixture']})
    cases = ns['packet']['cases']
    assert all(isinstance(c['id'], str) and c['review_status'] == 'not_reviewed' for c in cases)
    assert all(c['payload_hash'] == payload_hash(c['source_payload']) for c in cases)
    assert ns['integrity_table'].detected.tolist() == [True, True, True]
    edited = copy.deepcopy(ns['packet'])
    edited['cases'][0]['payload_hash'] = 'f' * 64
    with pytest.raises(ValueError):
        validate_review_packet(edited)


def test_saved_outputs_and_shared_helpers():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    assert 'from eval.nonmonotonic_review import build_review_packet, validate_review_packet' in code
    assert 'def build_review_packet' not in code
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in cells)
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
