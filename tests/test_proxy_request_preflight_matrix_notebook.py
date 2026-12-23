"""AP705: execute real in-process transports and reconcile saved/displayed evidence."""
import hashlib
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / 'notebooks/proxy_request_preflight_matrix_offline.ipynb'


def outputs(nb):
    return [o['data']['application/json'] for c in nb.cells for o in c.get('outputs', [])
            if 'application/json' in o.get('data', {})]


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(PATH, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell("""
from IPython import display as _display_module
import pandas as _pd
_frames = []
_original_display = _display_module.display
def _capture_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, _pd.DataFrame):
            _frames.append(obj.to_dict(orient='records'))
    return _original_display(*objects, **kwargs)
_display_module.display = _capture_display
"""))
    nb.cells.append(nbformat.v4.new_code_cell("display(JSON({'frames': _frames}))"))
    return NotebookClient(nb, timeout=180, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def assert_ledger(payload):
    provenance, evidence, tables = payload[:3]
    rows = evidence['ledger']
    assert len(rows) == provenance['denominator_requests'] == 256
    assert provenance['denominator_cases'] == 128
    assert provenance['seed'] == 705
    assert provenance['review_status'] == evidence['review_status'] == 'not_reviewed'
    assert provenance['synthetic_only'] is evidence['synthetic_only'] is True
    cases = [{k:r[k] for k in ('case_id','options','expected_status','fields','model','mode')}
             for r in rows if r['transport'] == 'HTTP']
    assert hashlib.sha256(json.dumps(cases, sort_keys=True, ensure_ascii=False).encode()).hexdigest() == provenance['fixture_sha256']
    for path, digest in provenance['source_sha256'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest() == digest
    assert tables['accepted'] == 80 and tables['rejected'] == tables['lazy_replays'] == 176
    expected_status = {name:422 for name in ('unknown_n','unknown_top_p_null','unknown_tools',
        'unknown_response_format','typo_temperature','typo_max_tokens','unknown_null','stream_null')}
    expected_status.update({name:400 for name in ('temperature_nonnull','max_tokens_nonnull','stream_true')})
    assert len({(r['case_id'], r['transport'], r['model'], r['mode']) for r in rows}) == 256
    reconstructed = []
    for row in rows:
        status = expected_status.get(row['case_id'], 200)
        assert status == row['status'] == row['expected_status']
        counts = row['counts']
        if status != 200:
            assert set(counts) == {'pipeline','router','factory','backend','encoder','store','cache_get','cache_put'}
            assert all(v == 0 for v in counts.values())
            assert row['stats_before'] == row['stats_after']
            assert row['lazy_counts'] == {'pipeline_constructor':0, 'store_constructor':0}
            if status == 422:
                assert [e['loc'] for e in row['response']['detail']] == [['body', f] for f in row['fields']]
        else:
            assert counts == dict(pipeline=1, router=int(row['model']=='auto'), factory=1, backend=1,
                                 encoder=1, store=1, cache_get=int(row['model']=='auto'), cache_put=1)
            assert row['stats_before']['total_requests'] == 0
            assert row['stats_after']['total_requests'] == 1
            assert row['stats_after']['total_cost_usd'] is None
        reconstructed.append(dict(case_id=row['case_id'], transport=row['transport'], model=row['model'], mode=row['mode'],
            status=status, error_location=json.dumps([e['loc'] for e in row['response']['detail']]) if status==422 else ('detail' if status==400 else 'none'),
            stats_unchanged=row['stats_before']==row['stats_after'], request_delta=int(status==200), **counts))
    frame = pd.DataFrame(reconstructed)
    summary = frame.groupby(['case_id','transport','status'], sort=False).agg(requests=('status','size'), pipeline_calls=('pipeline','sum'), router_calls=('router','sum'), factory_calls=('factory','sum'), cache_get_calls=('cache_get','sum'), cache_put_calls=('cache_put','sum'), store_calls=('store','sum'), sqlite_rows_added=('request_delta','sum')).reset_index()
    assert summary.to_dict(orient='records') == tables['summary']
    assert frame.loc[(frame.transport=='HTTP') & (frame.model=='auto') & (frame['mode']=='full')].to_dict(orient='records') == tables['detail']


def test_clean_kernel_and_rendered_tables(executed):
    payload = outputs(executed)
    assert_ledger(payload)
    assert payload[3]['frames'] == [payload[2]['summary'], payload[2]['detail']]
    assert not [o for c in executed.cells for o in c.get('outputs', []) if o.output_type == 'error']
    html = [o['data']['text/html'] for c in executed.cells for o in c.get('outputs', []) if 'text/html' in o.get('data', {})]
    assert len(html) == 2 and all('<table' in text for text in html)


def test_saved_outputs_and_readme():
    assert_ledger(outputs(nbformat.read(PATH, as_version=4)))
    readme = (ROOT/'examples/proxy_request_preflight_matrix_notebook_README.md').read_text()
    for text in ('week06.md', 'POST /v1/chat/completions', 'SDK', 'ASGITransport', '422', '400', 'null', 'not_reviewed'):
        assert text in readme
    for target in ('notebooks/proxy_request_preflight_matrix_offline.ipynb', 'docs/templates/weeks/week06.md'):
        assert (ROOT/target).is_file()
