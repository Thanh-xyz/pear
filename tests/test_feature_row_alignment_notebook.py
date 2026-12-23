"""AP489: helper parity, parameter filters and offline clean-kernel saved UI."""
import json
from pathlib import Path
from unittest.mock import patch

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/feature_row_alignment_offline.ipynb'
GUARD = '''
import builtins, socket
_original_import = builtins.__import__
def forbidden(*args, **kwargs):
    raise AssertionError('offline notebook: forbidden network/model')
def offline_import(name, *args, **kwargs):
    if name.split('.')[0] in {'torch', 'transformers', 'sentence_transformers', 'openai', 'httpx', 'requests'}:
        forbidden()
    return _original_import(name, *args, **kwargs)
builtins.__import__ = offline_import
socket.socket.connect = forbidden
socket.socket.connect_ex = forbidden
socket.create_connection = forbidden
'''


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


@pytest.fixture(scope='module')
def namespace():
    from examples import feature_row_alignment_offline as helper
    ns = {}
    with patch.object(helper, 'run_example', wraps=helper.run_example) as spy:
        for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert spy.call_count == 1
    return ns


def test_clean_kernel_and_saved_outputs(executed):
    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert sum('text/html' in o.get('data', {}) for o in outputs) >= 8
        text = json.dumps(outputs, ensure_ascii=False)
        for marker in ('0001', '0010', 'not_reviewed', 'fixture_sha256',
                       'wrong_feature_ids', 'changed_prediction_ids', 'held-out'):
            assert marker in text
    # Saved display values must equal actual fresh-kernel values, not just exist.
    fresh = [c for c in executed.cells[1:] if c.cell_type == 'code']
    saved = [c for c in nbformat.read(NOTEBOOK, as_version=4).cells if c.cell_type == 'code']
    for actual, stored in zip(fresh, saved):
        for mime in ('text/html', 'text/plain'):
            assert [o.get('data', {}).get(mime) for o in actual.outputs] == [
                o.get('data', {}).get(mime) for o in stored.outputs]


def test_tables_match_helper(namespace):
    from examples.feature_row_alignment_offline import run_example
    expected = run_example()
    ns = namespace
    assert ns['report'] == expected['report']
    pd.testing.assert_frame_equal(ns['comparisons'].drop(columns='condition'),
                                  pd.DataFrame(expected['report']['comparisons']))
    pd.testing.assert_frame_equal(ns['negative_control'][list(expected['report']['negative_control'][0])],
                                  pd.DataFrame(expected['report']['negative_control']))
    assert len(ns['conditions']) == 8 and len(ns['comparisons']) == 24
    ids = ns['id_table']
    assert len(ids) == 10 and ids.id.map(lambda x: isinstance(x, str) and x.startswith('0')).all()
    train, ev = ids.query("split == 'train'"), ids.query("split == 'evaluation'")
    assert set(train.pandas_index) & set(ev.pandas_index) == {22, 91}
    assert set(train.id).isdisjoint(ev.id)
    assert ns['metadata']['review_status'] == 'not_reviewed'
    assert ns['metadata']['heldout_auc'] is None
    assert ns['metadata']['heldout_apgr'] is None
    assert ns['mapping_table'].id.tolist() == [x[0] for x in expected['fixture']['embedding_items']]
    assert len(ns['witness_ids']) == 12
    assert ns['negative_control'].wrong_feature_count.tolist() == [4, 4, 4]


def test_filters_and_plot(namespace):
    ns = namespace
    select = ns['filter_comparisons']
    for variant in ns['comparisons'].variant.unique():
        assert len(select(variant=variant)) == 8
        for condition in ns['conditions'].condition:
            row = select(variant, condition)
            assert len(row) == 1
            assert row.variant.iloc[0] == variant and row.condition.iloc[0] == condition
    for condition in ns['conditions'].condition:
        assert len(select(condition=condition)) == 3
    with pytest.raises(ValueError):
        select('missing')
    with pytest.raises(ValueError):
        select(condition='missing')
    assert len(select()) == 24
    assert len(ns['axes']) == 2
    for ax in ns['axes']:
        assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
        assert ax.get_ylim()[0] == 0
    assert list(ns['axes'][0].lines[0].get_ydata()) == ns['delta_by_variant'].tolist()


def test_offline_guard_active(executed):
    assert executed.cells[0].execution_count == 1
    assert 'socket.socket.connect = forbidden' in executed.cells[0].source
