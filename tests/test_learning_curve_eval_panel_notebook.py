"""AP575: saved/fresh notebook semantics, not another AUC implementation."""
from copy import deepcopy
from pathlib import Path

import nbformat
import pytest
from nbclient import NotebookClient

from examples.learning_curve_eval_panel_control_offline import run_example

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / 'notebooks/learning_curve_eval_panel_control_offline.ipynb'
MIME = 'application/vnd.ap575.panel-evidence+json'


def evidence(notebook):
    cells = [c for c in notebook.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in cells)
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
    assert sum('text/html' in o.get('data', {}) for o in outputs) >= 2
    payloads = [o.data[MIME] for o in outputs if MIME in o.get('data', {})]
    assert len(payloads) == 1
    payload = payloads[0]
    markdown = [o.get('data', {}).get('text/markdown') for o in outputs]
    assert payload['interpretation'] in markdown
    return payload


def assert_semantics(notebook, expected):
    payload = evidence(notebook)
    # Full equality covers every fraction/panel, counts, IDs, members, hashes,
    # statuses and undefined reasons, with no recomputed AUC algorithm.
    assert payload['report'] == expected
    plot = payload['plot']
    assert plot['xlabel'] == 'Nominal train fraction (%) — no training performed'
    assert plot['ylabel'] == 'ROC AUC (unitless)'
    assert plot['legend_title'] == 'Evaluation panel'
    assert plot['ylim'] == [0.0, 1.0]
    assert plot['xticks'] == [100 * f for f in expected['fractions']]
    assert plot['title'] == 'Frozen predictor: evaluation composition can mimic learning'
    assert len(plot['lines']) == 2
    captions = []
    for line, mode in zip(plot['lines'], ('changing_panel', 'common_panel'), strict=True):
        rows = [r for r in expected['metrics'] if r['panel'] == mode]
        assert line == dict(label=mode.replace('_', ' '),
                            x=[100 * r['fraction'] for r in rows],
                            y=[r['auc'] for r in rows])
        r = rows[0]
        captions.append(f"{mode.replace('_', ' ')}: n={r['n_samples']} samples, "
                        f"{r['n_groups']} groups ({r['n_positive']}+/{r['n_negative']}−) per level")
    assert plot['captions'] == ['\n'.join(captions)]
    narrative = payload['interpretation']
    assert 'no training is performed' in narrative
    for r in expected['metrics']:
        assert (f"- {r['panel']} @ {r['fraction'] * 100:g}%: AUC={r['auc']:.6g}; "
                f"n={r['n_samples']} samples / {r['n_groups']} groups / "
                f"{r['n_positive']} positive / {r['n_negative']} negative.") in narrative


@pytest.fixture(scope='module')
def notebooks():
    saved = nbformat.read(PATH, as_version=4)
    nbformat.validate(saved)
    fresh = deepcopy(saved)
    for c in fresh.cells:
        if c.cell_type == 'code':
            c.outputs = []
            c.execution_count = None
    fresh.cells.insert(0, nbformat.v4.new_code_cell(
        "import socket\n"
        "def deny_network(*args, **kwargs):\n"
        "    raise AssertionError('AP575 must stay offline')\n"
        "socket.socket.connect = deny_network\n"
        "socket.create_connection = deny_network\n"))
    NotebookClient(fresh, timeout=180, kernel_name='python3',
                   resources={'metadata': {'path': str(ROOT / 'notebooks')}}).execute()
    return saved, fresh


def test_saved_and_clean_kernel_outputs_match_harness(notebooks):
    expected = run_example()
    for notebook in notebooks:
        assert notebook.metadata.synthetic_only is True
        assert notebook.metadata.review_status == 'not_reviewed'
        assert_semantics(notebook, expected)
    assert evidence(notebooks[0]) == evidence(notebooks[1])


@pytest.mark.parametrize('mutation', ['membership_sha256', 'scores_sha256', 'panel',
                                    'auc', 'n_samples', 'n_groups', 'n_positive',
                                    'n_negative', 'common_ids', 'plot_auc', 'caption'])
def test_in_memory_output_corruption_is_detected(notebooks, mutation):
    notebook = deepcopy(notebooks[0])
    payload = evidence(notebook)
    report = payload['report']
    if mutation in ('membership_sha256', 'scores_sha256'):
        report['manifests'][0][mutation] = '0' * 64
    elif mutation == 'panel':
        report['metrics'][0]['panel'], report['metrics'][1]['panel'] = (
            report['metrics'][1]['panel'], report['metrics'][0]['panel'])
    elif mutation == 'common_ids':
        report['common_ids'] = report['common_ids'][:-1]
    elif mutation == 'plot_auc':
        payload['plot']['lines'][0]['y'][0] += .01
    elif mutation == 'caption':
        payload['plot']['captions'] = ['wrong denominator']
    else:
        report['metrics'][0][mutation] += 1
    with pytest.raises(AssertionError):
        assert_semantics(notebook, run_example())


def test_notebook_delegates_metrics_and_preserves_limits(notebooks):
    source = '\n'.join(c.source for c in notebooks[0].cells)
    assert 'report = run_example()' in source
    assert 'roc_auc_score' not in source
    assert 'not a real model learning curve' in source
    assert 'held-out' in source
    assert 'not_reviewed' in source
