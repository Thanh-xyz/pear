"""AP579: saved presentation and clean offline execution, not production Verify."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pytest

from examples.verify_error_localization_offline import demo, fixture_hash, fixtures

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/verify_error_localization_offline.ipynb'
SCHEMA = 'ap579-verify-localization-notebook-v1'
METRICS = ('detection', 'localize_any', 'localize_exact', 'false_rejection')
Y_LABEL = 'Tỷ lệ; mẫu số = 3 lời giải sai có verdict + annotation đã biết'


def saved_contract(notebook):
    matches = [o['data']['application/json'] for c in notebook['cells']
               for o in c.get('outputs', [])
               if o.get('data', {}).get('application/json', {}).get('schema') == SCHEMA]
    assert len(matches) == 1
    return matches[0]


def expected_contract():
    results = demo()
    table = [{'verifier': name, 'metric': metric, **r[metric],
              'n_wrong': r['n_wrong'],
              'unknown_localization_wrong': r['n_localization_unknown_wrong']}
             for name, r in results.items() for metric in METRICS]
    return {'schema': SCHEMA, 'fixture_sha256': fixture_hash(fixtures()),
            'source': 'synthetic', 'review_status': 'not_reviewed',
            'seed': None, 'seed_reason': 'deterministic; no random sampling',
            'usage': None, 'cost': None, 'verifiers': results, 'table': table,
            'chart': {'rows': [r for r in table if r['verifier'] != 'unannotated'
                               and r['metric'] != 'false_rejection'],
                      'xlabel': 'Verifier (synthetic / not_reviewed)',
                      'ylabel': Y_LABEL,
                      'omitted': 'unannotated: localization unknown, denominator=0; not zero'}}


def assert_saved_contract(notebook):
    code = [c for c in notebook['cells'] if c['cell_type'] == 'code']
    assert [c['execution_count'] for c in code] == list(range(1, len(code) + 1))
    assert all(c['outputs'] for c in code)
    assert not any(o['output_type'] == 'error' for c in code for o in c['outputs'])
    images = [o['data']['image/png'] for c in code for o in c['outputs']
              if 'image/png' in o.get('data', {})]
    assert len(images) == 1
    import base64
    assert base64.b64decode(''.join(images[0])).startswith(b'\x89PNG\r\n\x1a\n')
    saved = saved_contract(notebook)
    assert saved == expected_contract()
    assert saved['verifiers']['precise']['detection'] == saved['verifiers']['imprecise']['detection']
    assert saved['verifiers']['precise']['localize_exact']['count'] == 3
    assert saved['verifiers']['imprecise']['localize_exact']['count'] == 0
    missing = saved['verifiers']['unannotated']
    assert missing['localize_exact'] == {'count': 0, 'denominator': 0, 'rate': None}
    assert missing['n_localization_unknown_wrong'] == 3


def test_saved_output_contract():
    assert_saved_contract(json.loads(NOTEBOOK.read_text(encoding='utf-8')))


def test_clean_namespace_offline_matches_saved(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden in AP579 notebook')
    for obj, attr in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                      (socket, 'create_connection'), (socket, 'getaddrinfo')):
        monkeypatch.setattr(obj, attr, denied)
    monkeypatch.chdir(ROOT)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import IPython.display
    captured = []
    monkeypatch.setattr(IPython.display, 'display', lambda obj: captured.append(obj))
    monkeypatch.setattr(plt, 'show', lambda: None)
    notebook = json.loads(NOTEBOOK.read_text(encoding='utf-8'))
    namespace = {}
    try:
        for cell in notebook['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), namespace)
        assert namespace['provenance'] == saved_contract(notebook) == expected_contract()
        assert any(isinstance(o, IPython.display.JSON) and o.data == namespace['provenance']
                   for o in captured)
        # Actual data/axis consumed by matplotlib, not only a declared JSON label.
        plot = namespace['plot']
        assert plot.to_dict(orient='records') == expected_contract()['chart']['rows']
        table = namespace['table']
        assert table.loc[(table.verifier == 'unannotated') &
                         table.metric.isin(['localize_any', 'localize_exact']), 'rate'].isna().all()
        ax = namespace['ax']
        assert ax.get_ylabel() == Y_LABEL
        assert ax.get_xlabel() == expected_contract()['chart']['xlabel']
        pivot = plot.pivot(index='verifier', columns='metric', values='rate')
        for container, column in zip(ax.containers, pivot.columns):
            assert [p.get_height() for p in container] == pivot[column].tolist()
        assert ax.get_ylim()[0] == 0
        assert [t.get_text() for t in ax.get_legend().get_texts()] == list(pivot.columns)
        # AP7033: tight_layout cannot fit the long rotated label in the old 4-inch canvas.
        # Check actual rendered extents rather than relaxing the denominator label.
        figure = ax.figure
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        for artist in (ax.yaxis.label, ax.xaxis.label, ax.title, ax.get_legend()):
            bounds = artist.get_window_extent(renderer)
            assert bounds.x0 >= 0 and bounds.y0 >= 0
            assert bounds.x1 <= figure.bbox.width and bounds.y1 <= figure.bbox.height
    finally:
        plt.close('all')


@pytest.mark.parametrize('fault', ['null_to_zero', 'denominator', 'chart_denominator',
                                  'table_null_to_zero', 'coverage', 'fixture_hash'])
def test_tampered_saved_output_rejected(fault):
    notebook = deepcopy(json.loads(NOTEBOOK.read_text(encoding='utf-8')))
    saved = saved_contract(notebook)
    if fault == 'null_to_zero':
        saved['verifiers']['unannotated']['localize_exact']['rate'] = 0
    elif fault == 'denominator':
        saved['verifiers']['imprecise']['localize_exact']['denominator'] = 4
    elif fault == 'chart_denominator':
        saved['chart']['rows'][0]['denominator'] = 4
    elif fault == 'table_null_to_zero':
        next(r for r in saved['table'] if r['verifier'] == 'unannotated'
             and r['metric'] == 'localize_any')['rate'] = 0
    elif fault == 'coverage':
        saved['verifiers']['unannotated']['n_localization_unknown_wrong'] = 0
    else:
        saved['fixture_sha256'] = 'tampered'
    with pytest.raises(AssertionError):
        assert_saved_contract(notebook)
