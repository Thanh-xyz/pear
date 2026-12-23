"""AP111: execute notebook offline and verify persisted helper membership."""
import builtins
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest

from examples.loso_manifest_offline import run_example, content_hash

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/57_loso_membership_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    ns = {'__name__': '__main__', 'ARTIFACT_ROOT': tmp_path_factory.mktemp('ap111')}
    real_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.split('.')[0] in {'torch', 'transformers', 'sentence_transformers',
                                  'requests', 'httpx', 'huggingface_hub', 'openai'}:
            raise AssertionError(f'Backend/API forbidden: {name}')
        return real_import(name, *args, **kwargs)

    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden')

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(builtins, '__import__', guarded_import)
        for target, attr in [(socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                             (socket, 'create_connection'), (socket, 'getaddrinfo')]:
            patch.setattr(target, attr, denied)
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_unchanged_helper_delegation():
    nb = nbformat.read(NOTEBOOK, 4)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    assert 'from examples.loso_manifest_offline import run_example, content_hash' in code
    assert code.count('run_example(') == 1
    for forbidden in ['.fit(', 'run_loso_ablation(', 'read_csv(', 'read_parquet(', '.predict(']:
        assert forbidden not in code
    text = '\n'.join(c.source for c in nb.cells)
    for term in ['RecordingRouter', 'not_reviewed', 'pending', 'membership_only', 'AP053']:
        assert term in text


def test_membership_counts_filters_and_hashes(executed):
    ns = executed
    expected = run_example()
    assert ns['report'] == expected
    assert ns['sources'].rows.tolist() == [3] * 4
    assert ns['sources'].groups.tolist() == [3] * 4
    assert len(ns['membership']) == 48
    assert ns['membership'].review_status.eq('not_reviewed').all()
    assert ns['metadata']['fixture_sha256'] == content_hash(expected['fixture'])
    for fold in expected['manifests']:
        held = fold['held_out_source']
        members = ns['filter_membership'](held_out_source=held)
        assert len(members) == 12 and set(members.id) == set(ns['fixture'].id)
        assert members.id.nunique() == 12
        train = members.loc[members.partition.eq('train')]
        evaluation = members.loc[members.partition.eq('eval')]
        assert set(train.id).isdisjoint(evaluation.id)
        assert set(train.group_id).isdisjoint(evaluation.group_id)
        assert set(evaluation.source) == {held}
        assert held not in set(train.source)
        assert members.groupby('partition').size().to_dict() == {'eval': 3, 'purged': 4, 'train': 5}
        assert members.groupby('partition').group_id.nunique().to_dict() == {'eval': 3, 'purged': 2, 'train': 4}
        for source in ns['sources'].source:
            selected = ns['filter_membership'](source, held)
            assert len(selected) == 3 and set(selected.source) == {source}
    with pytest.raises(ValueError):
        ns['filter_membership']('not-a-source')
    assert len(ns['by_source']) == 48
    assert ns['by_source'].rows.sum() == 48


def test_artifacts_and_plot_axes(executed):
    ns = executed
    root = ns['ARTIFACT_ROOT']
    assert json.loads((root / 'helper_report.json').read_text()) == run_example()
    assert json.loads((root / 'observed.json').read_text()) == ns['observed']
    for name in ['sources', 'counts', 'membership', 'by_source']:
        pd.testing.assert_frame_equal(pd.read_csv(root / f'{name}.csv'), ns[name])
    assert (root / 'loso_membership.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    manifest = json.loads((root / 'artifact_manifest.json').read_text())
    assert set(manifest) == {'helper_report.json', 'observed.json', 'sources.csv', 'counts.csv',
                             'membership.csv', 'by_source.csv', 'loso_membership.png', 'report.md'}
    for name, digest in manifest.items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
    for ax, unit in zip(ns['axes'], ['rows', 'groups']):
        assert ax.get_ylim()[0] == 0
        assert unit in ax.get_ylabel() and 'source' in ax.get_xlabel()
        assert ax.get_legend() is not None
        assert len(ax.patches) == 12


def test_saved_run_all_matches_helper():
    nb = nbformat.read(NOTEBOOK, 4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    evidence = [o.data['application/json'] for o in outputs if 'application/json' in o.get('data', {})]
    assert len(evidence) == 1
    expected = run_example()
    assert evidence[0]['manifests'] == expected['manifests']
    assert evidence[0]['metadata']['fixture_sha256'] == expected['fixture_sha256']
    assert evidence[0]['metadata']['heldout_generalization'] == 'pending'
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    html = '\n'.join(o.get('data', {}).get('text/markdown', '') for o in outputs)
    for row in expected['fixture']:
        assert row['id'] in html and row['group_id'] in html
