"""AP391: independent exhaustive display oracle, offline and saved-output checks."""
import hashlib
import itertools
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

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/route_label_uncertainty_offline.ipynb'


def test_tables_heatmaps_exhaustive_offline(tmp_path, monkeypatch):
    from examples import route_label_uncertainty_offline as harness
    from eval.error_analysis import routing_confusion_matrix
    original = harness.run_example
    expected = original()
    calls = []

    def spy():
        calls.append(True)
        return original()

    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden')

    monkeypatch.setattr(harness, 'run_example', spy)
    monkeypatch.chdir(tmp_path)
    ns = {'AP391_REPO_ROOT': ROOT}
    nb = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(nb)
    try:
        # Restore even the socket attributes changed by the notebook itself.
        with monkeypatch.context() as guard:
            for name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
                guard.setattr(socket.socket, name, denied)
            for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
                guard.setattr(socket, name, denied)
            for cell in nb.cells:
                if cell.cell_type == 'code':
                    exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
            with pytest.raises(RuntimeError, match='network forbidden'):
                socket.create_connection(('example.invalid', 443))
        assert calls == [True]
        assert ns['result'] == expected
        rows = harness.synthetic_fixture()
        observations = []
        matrices = []
        solvable = []
        for labels in itertools.product(*(r['acceptable_labels'] for r in rows)):
            counts = dict.fromkeys(('exact', 'under_route', 'over_route', 'unsolvable_label3'), 0)
            matrix = np.zeros((3, 4), dtype=int)
            for row, label in zip(rows, labels):
                p = row['predicted_tier']
                route = ('unsolvable_label3' if label == 3 else 'exact' if p == label
                         else 'under_route' if p < label else 'over_route')
                counts[route] += 1
                matrix[p, label] += 1
            observations.append(counts)
            matrices.append(matrix)
            solvable.append(sum(label != 3 for label in labels))
        assert len(matrices) == 8
        for row in ns['summary'].to_dict('records'):
            values = [o[row['route']] for o in observations]
            assert row['count_min'] == min(values)
            assert row['count_max'] == max(values)
            assert row['all_valid_pairs'] == 3
            assert row['rate_min_all_valid_pairs'] == min(values) / 3
            assert row['rate_max_all_valid_pairs'] == max(values) / 3
        assert ns['denominators'].to_dict('records') == [
            {'population': 'all_valid_pairs', 'count_min': 3, 'count_max': 3},
            {'population': 'solvable_pairs', 'count_min': min(solvable), 'count_max': max(solvable)}]
        pd.testing.assert_frame_equal(ns['per_id'].drop(columns='review_status'),
                                      pd.DataFrame(expected['combined']['per_id']))
        assert set(ns['per_id'].review_status) == {'not_reviewed'}
        for ax, endpoint, reducer in zip(ns['axes'], ('min', 'max'), (np.min, np.max)):
            oracle = reducer(np.stack(matrices), axis=0)
            np.testing.assert_array_equal(ns['heatmaps'][endpoint], oracle)
            np.testing.assert_array_equal(ax.images[0].get_array(), oracle)
            assert ax.images[0].get_clim() == (0, 3)
            assert ax.get_xlabel() and ax.get_ylabel()
            assert [t.get_text() for t in ax.texts] == [str(v) for v in oracle.flat]
            assert [t.get_text() for t in ax.get_xticklabels()] == ['0', '1', '2', '3 (unsolvable)']
        assert ns['fig'].axes[-1].get_ylabel() == 'Count (IDs); all_valid_pairs = 3'
        assert ns['cells']['max'].sum() == 6 > 3
        baseline = [{**r, 'label': r['acceptable_labels'][0]} for r in ns['singleton_fixture']]
        pd.testing.assert_frame_equal(ns['singleton_matrix'], routing_confusion_matrix(baseline)['matrix'], check_names=False)
        assert not list(tmp_path.iterdir())
    finally:
        plt.close('all')


def test_saved_clean_outputs_and_hashes():
    from examples.route_label_uncertainty_offline import synthetic_fixture
    nb = nbformat.read(NOTEBOOK, 4)
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    assert not any(o.output_type == 'error' for c in code for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in code for o in c.outputs) == 1
    assert sum('text/html' in o.get('data', {}) for c in code for o in c.outputs) == 4
    provenance = json.loads(''.join(o.get('text', '') for o in code[0].outputs if o.output_type == 'stream'))
    assert provenance['fixture_sha256'] == hashlib.sha256(json.dumps(synthetic_fixture(), sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    for path, digest in provenance['source_sha256'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
    assert provenance['review_status'] == 'not_reviewed'
    assert provenance['synthetic_only'] is True
    assert provenance['network'] == 'denied'
    assert provenance['seed'] is provenance['provider_cost_usd'] is provenance['token_usage'] is None
    markdown = '\n'.join(c.source for c in nb.cells if c.cell_type == 'markdown')
    for phrase in ('marginal', 'not confidence intervals', 'jointly', 'Missing', '30', '20'):
        assert phrase in markdown
