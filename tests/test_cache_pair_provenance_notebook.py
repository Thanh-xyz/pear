"""AP158 synthetic notebook UI: shared gates, immutable filters, saved evidence."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import pytest

from eval.cache_pair_review import build_pair_packet, to_cache_eval_pairs, validate_pair_reviews

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/71_cache_pair_provenance_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    ns = {'ARTIFACT_ROOT': tmp_path_factory.mktemp('ap158')}

    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden')

    with pytest.MonkeyPatch.context() as patch:
        for target, attr in [(socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                             (socket, 'create_connection'), (socket, 'getaddrinfo')]:
            patch.setattr(target, attr, denied)
        for cell in nbformat.read(NOTEBOOK, 4).cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_default_and_findings(executed):
    ns = executed
    assert ns['reference'] == build_pair_packet(ns['source'])
    assert validate_pair_reviews(ns['reference'], ns['simulated']) == {'rows': 4, 'reviewed_rows': 4}
    assert all(c['review_status'] == 'not_reviewed' for c in ns['reference']['cases'])
    assert all('simulated_not_human' in c['reviewer'] for c in ns['simulated']['cases'])
    assert len(ns['findings']) == 7
    assert all(f['blocked'] for f in ns['findings'])
    assert ns['summary']['human_reviewed_pairs'] == 0


def test_filter_independence(executed):
    ns = executed
    packet = ns['reference']
    before = deepcopy(packet)
    for status, count in [('not_reviewed', 4), ('confirmed', 0), ('rejected', 0)]:
        assert len(ns['filter_pairs'](packet, status=status)) == count
    selected = ns['filter_pairs'](packet, label='paraphrase', pair_id='010')
    assert len(selected) == 1
    selected[0]['provenance']['seed'] = 'edited'
    selected[0]['content_hash'] = 'edited'
    assert packet == before
    assert ns['digest'](packet) == ns['reference_digest']


@pytest.mark.parametrize('scenario', ['text', 'content_hash', 'embedding_hash', 'missing', 'extra'])
def test_binding_fail_closed(executed, scenario):
    ns = executed
    packet, vectors = deepcopy(ns['simulated']), deepcopy(ns['embeddings'])
    if scenario == 'text':
        packet['cases'][0]['query_question'] += ' edited'
    elif scenario == 'content_hash':
        packet['cases'][0]['content_hash'] = 'stale'
    elif scenario == 'embedding_hash':
        vectors['010']['content_hash'] = 'stale'
    elif scenario == 'missing':
        del vectors['010']
    else:
        vectors['extra'] = deepcopy(vectors['010'])
    with pytest.raises(ValueError):
        to_cache_eval_pairs(ns['reference'], packet, vectors)


def test_rehashed_edit_and_reordered_identity(executed):
    ns = executed
    rows = ns['source'].to_dict('records')
    rows[0]['query_question'] += ' changed and rehashed'
    rebuilt = build_pair_packet(rows)
    with pytest.raises(ValueError, match='trusted'):
        validate_pair_reviews(ns['reference'], rebuilt)
    # Rebuild packet hash through public API after reversing trusted source order.
    reversed_packet = build_pair_packet(ns['source'].iloc[::-1])
    decisions = {c['pair_id']: c for c in ns['simulated']['cases']}
    for case in reversed_packet['cases']:
        for field in ['review_status', 'confirmed_label', 'reviewer', 'comment']:
            case[field] = decisions[case['pair_id']][field]
    pairs = to_cache_eval_pairs(ns['reference'], reversed_packet,
                               dict(reversed(list(ns['embeddings'].items()))))
    for case, pair in zip(reversed_packet['cases'], pairs):
        expected = ns['embeddings'][case['pair_id']]
        assert pair.query_question == case['query_question']
        assert pair.base_embedding.tolist() == expected['base_embedding']
        assert pair.query_embedding.tolist() == expected['query_embedding']
        assert pair.is_paraphrase == (case['confirmed_label'] == 'paraphrase')


def test_artifacts_and_chart(executed):
    ns = executed
    out = ns['OUT']
    manifest = json.loads((out / 'manifest.json').read_text())
    assert len(manifest) == 7
    for name, digest in manifest.items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    def reject(value):
        raise AssertionError(value)
    summary = json.loads((out / 'summary.json').read_text(), parse_constant=reject)
    assert summary == ns['summary']
    assert summary['threshold_selection'] is None
    assert ns['coverage'].groupby(['branch', 'proposed_label']).pair_count.sum().eq(2).all()
    assert ns['ax'].get_ylim()[0] == 0
    assert sum(p.get_height() for p in ns['ax'].patches) == 8
    assert ns['ax'].get_legend() is not None
    assert 'denominator = 2' in ns['ax'].get_ylabel()
    assert (out / 'review_coverage.png').read_bytes().startswith(b'\x89PNG')


def test_saved_clean_run():
    nb = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(nb)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    summary, = [o.data['application/json'] for o in outputs if 'application/json' in o.get('data', {})]
    assert summary['pair_count'] == 4 and summary['finding_count'] == 7
    for name, digest in summary['helpers'].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
