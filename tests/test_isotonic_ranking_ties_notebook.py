"""AP387: presentation parity, independent pair reference, offline execution."""
import hashlib
import importlib.util
import json
from pathlib import Path
import socket

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import nbformat
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/isotonic_ranking_ties_offline.ipynb'


def test_tables_pairs_and_plot_offline(tmp_path, monkeypatch):
    from examples import isotonic_ranking_ties_offline as harness
    original = harness.run_control
    calls = []

    def spy():
        calls.append(True)
        return original()

    def denied(*args, **kwargs):
        raise AssertionError('AP387 forbids network / live clients')

    monkeypatch.setattr(harness, 'run_control', spy)
    monkeypatch.chdir(tmp_path)
    for name in ('connect', 'connect_ex', 'sendto', 'sendmsg', 'bind', 'listen'):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
        monkeypatch.setattr(socket, name, denied)
    if importlib.util.find_spec('requests'):
        import requests
        monkeypatch.setattr(requests.Session, 'request', denied)
    if importlib.util.find_spec('httpx'):
        import httpx
        monkeypatch.setattr(httpx.Client, 'send', denied)
        monkeypatch.setattr(httpx.AsyncClient, 'send', denied)
    if importlib.util.find_spec('openai'):
        import openai
        monkeypatch.setattr(openai, 'OpenAI', denied)
        monkeypatch.setattr(openai, 'AsyncOpenAI', denied)
    ns = {'AP387_REPO_ROOT': ROOT}
    try:
        nb = nbformat.read(NOTEBOOK, 4)
        nbformat.validate(nb)
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert calls == [True]
        expected = original()
        assert ns['result'] == expected
        pd.testing.assert_frame_equal(ns['scores'], pd.DataFrame(expected['scores']))
        pd.testing.assert_frame_equal(ns['summary'], pd.DataFrame(expected['summary']))
        assert ns['partition_summary'].rows.tolist() == [8, 4]
        assert set(ns['fit'].id).isdisjoint(ns['evaluation'].id)
        assert set(ns['fit'].content).isdisjoint(ns['evaluation'].content)
        # Independent literal reference: no AP316 pair_auc/compare_scores calls.
        raw = np.array([.35, .45, .55, .65])
        labels = np.array([0, 1, 0, 1])
        mapped = [raw, .125 + .75 * raw, np.full(4, .5)]
        assert [roc_auc_score(labels, s) for s in mapped] == [.75, .75, .5]
        reference = []
        for p in (1, 3):
            for n in (0, 2):
                row = {'id_positive': f'eval-{p}', 'id_negative': f'eval-{n}'}
                for key, values in zip(('score_before', 'strict_affine', 'isotonic'), mapped):
                    row[key + '_positive'], row[key + '_negative'] = values[p], values[n]
                    row[key + '_relation'] = 'win' if values[p] > values[n] else 'loss' if values[p] < values[n] else 'tie'
                reference.append(row)
        pd.testing.assert_frame_equal(ns['pair_table'], pd.DataFrame(reference))
        assert ns['pair_table'].score_before_relation.tolist() == ['win', 'loss', 'win', 'win']
        assert ns['pair_table'].isotonic_relation.tolist() == ['tie'] * 4
        for ax, values in zip(ns['axes'], mapped):
            np.testing.assert_array_equal(ax.lines[0].get_xdata(), raw)
            np.testing.assert_allclose(ax.lines[0].get_ydata(), values)
            for collection, label in zip(ax.collections, (0, 1)):
                np.testing.assert_allclose(collection.get_offsets(), np.column_stack((raw[labels == label], values[labels == label])))
            assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
            assert ax.get_xlim() == ax.get_ylim() == (0, 1)
        assert not list(tmp_path.iterdir())
    finally:
        plt.close('all')


def test_saved_clean_outputs_and_hash():
    from examples.isotonic_ranking_ties_offline import run_control
    nb = nbformat.read(NOTEBOOK, 4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 1
    text = ''.join(o.get('text', '') for o in cells[0].outputs if o.output_type == 'stream')
    provenance = json.loads(text)
    assert provenance['fixture_sha256'] == run_control()['manifest']['fixture_sha256']
    assert provenance['harness_sha256'] == hashlib.sha256((ROOT / provenance['source']).read_bytes()).hexdigest()
    assert provenance['review_status'] == 'not_reviewed'
    assert provenance['seed'] is None
    fixtures = run_control()['manifest']['fixtures']
    encoded = json.dumps(fixtures, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    assert provenance['fixture_sha256'] == hashlib.sha256(encoded).hexdigest()
    assert sum('text/html' in o.get('data', {}) for c in cells for o in c.outputs) == 5
