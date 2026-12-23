"""AP059 UI regression with network/backend and real-data access denied."""
import builtins
import copy
import io
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest

from eval.nonmonotonic_review import payload_hash

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/55_router_error_review_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(notebook)
    namespace = {'__name__': '__main__'}
    original_import = builtins.__import__
    def guarded_import(name, *args, **kwargs):
        if name.split('.')[0] in {'torch', 'transformers', 'requests', 'httpx', 'openai', 'datasets'}:
            raise AssertionError(f'Backend/network library forbidden: {name}')
        return original_import(name, *args, **kwargs)
    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden in AP059')
    def guard_open(original):
        def guarded(file, *args, **kwargs):
            if isinstance(file, (str, Path)):
                path = Path(file).resolve()
                if path.is_relative_to(ROOT / 'data'):
                    raise AssertionError(f'Real-data access forbidden: {path}')
            return original(file, *args, **kwargs)
        return guarded
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(builtins, '__import__', guarded_import)
        patch.setattr(builtins, 'open', guard_open(builtins.open))
        patch.setattr(io, 'open', guard_open(io.open))
        for attr in ['connect', 'connect_ex']:
            patch.setattr(socket.socket, attr, denied)
        for attr in ['create_connection', 'getaddrinfo']:
            patch.setattr(socket, attr, denied)
        for cell in notebook.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), namespace)
    return namespace


def test_confusion_and_source_denominators(executed):
    ns = executed
    assert ns['confusion']['n_total'] == 6
    assert ns['confusion']['n_valid'] == 5
    assert ns['confusion']['n_excluded_unknown'] == 1
    assert ns['confusion_table'].shape == (3, 4)
    assert ns['confusion_table'].to_numpy().sum() == 5
    sources = ns['route_by_source'].set_index('source')
    assert sources.loc['synthetic-A', 'under_route_rate'] == .5
    assert sources.loc['synthetic-A', 'over_route_rate'] == .5
    assert sources.loc['synthetic-B', 'under_route_rate'] == pytest.approx(1 / 3)
    assert sources.loc['<missing>', 'n_valid'] == 0
    assert pd.isna(sources.loc['<missing>', 'under_route_rate'])
    assert ns['sampling_table']['selected'].to_dict() == {'under_route': 2, 'over_route': 1}
    assert ns['sampling_table']['shortfall'].to_dict() == {'under_route': 28, 'over_route': 19}


def test_nonmonotonic_findings_not_rows(executed):
    assert executed['nm_counts'] == {'n_input_rows': 6, 'n_case_rows': 3, 'n_findings': 4}
    table = executed['nm_summary_table']
    all_pairs = table[table.source.eq('ALL')].set_index('pair')
    assert all_pairs.loc['local → flash', 'denominator'] == 3
    assert all_pairs.loc['local → pro', 'denominator'] == 4
    assert all_pairs.loc['flash → pro', 'denominator'] == 4
    assert all_pairs.findings.sum() == 4
    assert table.loc[table.denominator.eq(0), 'rate'].isna().all()


def test_filter_preserves_identity_and_is_detached(executed):
    ns = executed
    table = ns['case_table']
    assert len(table) == 7
    assert table.id.map(type).eq(str).all()
    assert table.group_id.notna().all()
    assert table.payload_hash.str.fullmatch('[0-9a-f]{64}').all()
    assert ns['filtered_cases'].id.tolist() == ['0001']
    assert ns['filter_cases'](table, source='<missing>').id.tolist() == ['0005']
    assert ns['filter_cases'](table, review_status='reviewed').empty
    assert ns['filter_cases'](table, error_type='absent').empty
    result = ns['filter_cases'](table, review_status=None)
    result.loc[:, 'review_status'] = 'changed'
    assert table.review_status.eq('not_reviewed').all()


def test_simulated_review_and_hash_detection(executed):
    ns = executed
    assert ns['SYNTHETIC_ONLY'] is True and ns['SEED'] == 42
    assert ns['fixture_sha256'] == payload_hash({'seed': 42, 'rows': ns['fixture']})
    changed = copy.deepcopy(ns['fixture'])
    changed[0]['question'] += '!'
    assert ns['fixture_sha256'] != payload_hash({'seed': 42, 'rows': changed})
    assert ns['simulated_summary']['n_reviewed'] == 1
    assert ns['simulated']['cases'][0]['reviewer'] == 'simulated-reviewer'
    assert all(c['review_status'] == 'not_reviewed' for c in ns['error_packet']['cases'])
    assert ns['integrity_table'].detected.tolist() == [True, True, True]


def test_saved_outputs_and_shared_packet_apis():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    for module in ['eval.error_analysis', 'eval.error_review', 'eval.nonmonotonic_review']:
        assert f'from {module} import' in code
    assert 'hashlib' not in code and 'def build_review_packet' not in code
    assert 'export_review_packet' not in code
    code_cells = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in code_cells)
    outputs = [out for c in code_cells for out in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
