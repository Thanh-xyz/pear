"""Synthetic-only end-to-end tests; no real label, plan or embedding file is opened."""
import json
import os
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from scripts import test_router_bounds_once as once


def encoded(rows):
    return b''.join((json.dumps(row) + '\n').encode() for row in rows)


def digest(data):
    return sha256(data).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
    return digest(path.read_bytes())


def cascade_row(key, label):
    tiers = once.diag.TIERS
    skipped = list(tiers[label + 1:]) if label is not None else []
    return dict(id=key, status='assigned' if label is not None else 'unknown_review',
                label=label, skipped=skipped, reason='', response_sha256={}, provenance={},
                slot_status={t: 'skipped_cascade' if t in skipped else 'complete' for t in tiers},
                **{f'correct_{t}': None if t in skipped else i == label for i, t in enumerate(tiers)})


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    diag = once.diag
    lock_path = tmp_path / 'heldout/test-once-lock.json'
    labels = tmp_path / 'labels-combined.jsonl'
    output = tmp_path / 'results'
    monkeypatch.setattr(once, 'LOCK', lock_path)
    monkeypatch.setattr(once, 'TRAIN_N', 12)
    monkeypatch.setattr(once.val, 'OUTPUT', tmp_path / 'bounds')
    for attr in ('DATASET', 'TRAIN', 'PLAN', 'EXPORT', 'OUTPUT', 'BGE'):
        monkeypatch.setattr(diag, attr, tmp_path / attr)
    paths = once._inputs(labels)
    for key, path in paths.items():
        if key.endswith('_csv'):
            save(path, b'synthetic\n')

    def identity(key, split):
        return dict(id=key, split=split, group_id='g' + key, source='fixture', gold='1',
                    question=f'Calculate number {key} plus twenty and find the answer')

    train = [dict(identity(f't{i}', 'train'), label=i % 4, label_status='assigned',
                  **{f'correct_{t}': i % 4 == j for j, t in enumerate(diag.TIERS)}) for i in range(12)]
    monkeypatch.setattr(diag, 'TRAIN_SHA', save(diag.TRAIN, encoded(train)))
    export = [cascade_row(k, y) for k, y in [('v', 1), ('vx', None), ('z', None),
                                             ('a', 0), ('b', 2), ('c', 3), ('x', None)]]
    heldout = [identity(r['id'], 'val' if r['id'].startswith('v') else 'test') for r in export]
    parents = [identity(r['id'], 'train') for r in train] + heldout
    save(diag.EXPORT, encoded(export))
    save(labels, encoded(train + export))
    ids = [r['id'] for r in reversed(train + heldout) if r['id'] not in ('v', 'vx', 'x', 'z')]
    ids_file = diag.BGE / 'emb_bge-m3_ids.json'
    array = diag.BGE / 'emb_bge-m3.npy'
    save(ids_file, ids)
    np.save(array, np.random.default_rng(8).normal(size=(len(ids), 1024)))
    meta = {'model_name': 'BAAI/bge-m3', 'artifacts': {
        p.name: {'sha256': diag.digest(p)} for p in (ids_file, array)}}
    monkeypatch.setattr(diag, 'BGE_MANIFEST_SHA', save(diag.BGE / 'emb_manifest.json', meta))

    excluded = digest(json.dumps({'val': ['vx'], 'test': ['x', 'z']}, sort_keys=True).encode())
    prior = dict(allow_labeled_subset=True, labels_sha256=diag.digest(labels), excluded_unknown_ids_sha256=excluded)
    val_path = lock_path.parent / 'out/val_lock.json'

    def pin_parent():
        prior['dataset_sha256'] = save(diag.DATASET, encoded(parents))
        save(val_path, prior)
        view = digest(encoded(heldout))
        plan = dict(collection_mode='cascade', splits=['val', 'test'], ordered_ids=[r['id'] for r in heldout],
                    input_pins=[{'sha256': prior['dataset_sha256']}, {}, {}, {}, {'sha256': view}],
                    parent_dataset_sha256=prior['dataset_sha256'], dataset_sha256=view, contract={'dataset_sha256': view})
        monkeypatch.setattr(once.cascade, 'PLAN_SHA256', save(diag.PLAN, plan))

    pin_parent()
    lock = dict(seed=42, diagnostic_threshold=.5, train_only_fit=True, allow_labeled_subset=True,
                primary_router='R1_tree', secondary_routers_reported_not_selected=[n for n in diag.ROUTERS if n != 'R1_tree'],
                input_sha256={k: diag.digest(p) for k, p in paths.items()},
                test_expected=dict(assigned=3, excluded_unknown=2, excluded_ids_sha256_expected='see val_lock = ' + excluded))
    monkeypatch.setattr(once, 'LOCK_SHA', save(lock_path, lock))
    args = ['--lock', str(lock_path), '--labels', str(labels), '--output-dir', str(output), '--confirm-test-once']
    return SimpleNamespace(args=args, output=output, lock=lock, paths=paths, heldout=heldout,
                           pin_parent=pin_parent, prior=prior, val_path=val_path, train=train)


def refuse(args):
    with pytest.raises(SystemExit) as exc:
        once.main(args)
    assert exc.value.code != 0


@pytest.mark.parametrize('fault', ['flag', 'lock', 'dir', 'receipt', 'table', 'overlap', 'excluded',
                                   'cache', 'labels_combined', 'cascade_export', 'val_router_bounds_csv',
                                   'val_pairwise_bounds_csv', 'val_router_diagnostics_csv',
                                   'val_router_diagnostics_script', 'val_router_bounds_script'])
def test_fail_closed(fixture, monkeypatch, fault):
    f = fixture
    if fault == 'flag':
        f.args.pop()
    elif fault == 'lock':
        save(once.LOCK, b'changed')
    elif fault == 'dir':
        f.output.mkdir()
    elif fault in ('receipt', 'table'):
        save(once.LOCK.parent / (once.DONE if fault == 'receipt' else once.TABLE), b'previous')
    elif fault == 'overlap':
        f.heldout[3]['group_id'] = f.train[0]['group_id']
        f.pin_parent()
    elif fault == 'excluded':
        f.prior['excluded_unknown_ids_sha256'] = '0' * 64
        save(f.val_path, f.prior)
    elif fault == 'cache':
        save(once.diag.BGE / 'emb_bge-m3.npy', b'changed')
    else:
        # Change the expected digest in the synthetic lock, never the pinned scripts.
        f.lock['input_sha256'][fault] = '0' * 64
        monkeypatch.setattr(once, 'LOCK_SHA', save(once.LOCK, f.lock))
    monkeypatch.setattr(once, '_evaluate', lambda *a: pytest.fail('must reject before fitting'))
    root = f.output.parent

    def snapshot():
        return {p: once.diag.digest(p) if p.is_file() else None for p in root.rglob('*')}

    before = snapshot()
    refuse(f.args)
    assert snapshot() == before


def test_real_routers_synthetic_data_once(fixture):
    f = fixture
    assert once.main(f.args) == 0
    assert {p.name for p in f.output.iterdir()} == {once.TABLE, 'test_pairwise_bounds.csv', 'test_manifest.json', once.DONE}
    manifest = json.loads((f.output / 'test_manifest.json').read_bytes())
    assert not {'id', 'question', 'label', 'response', 'correct_local'} & manifest.keys()
    assert all(r['question'] not in json.dumps(manifest) for r in f.heldout)
    assert manifest['lock_sha256'] == once.LOCK_SHA
    assert manifest['test_assigned'] == 3 and manifest['test_excluded'] == 2
    assert manifest['cost_usd'] is None and manifest['selection_on_test'] is False
    for key, value in f.lock['input_sha256'].items():
        assert manifest['input_sha256'][key] == value
    for name, value in manifest['output_sha256'].items():
        assert once.diag.digest(f.output / name) == value
    routers = pd.read_csv(f.output / once.TABLE)
    assert routers.loc[routers.is_primary, 'router'].tolist() == [f.lock['primary_router']]
    assert routers.cost_usd.isna().all() and routers.assigned_n.eq(3).all()
    pairs = pd.read_csv(f.output / 'test_pairwise_bounds.csv')
    assert len(pairs) == 10 and pairs.assigned_n.eq(3).all()
    receipt = json.loads((f.output / once.DONE).read_bytes())
    assert receipt == json.loads((once.LOCK.parent / once.DONE).read_bytes())
    assert (once.LOCK.parent / once.STARTED).is_file()
    assert receipt['manifest_sha256'] == once.diag.digest(f.output / 'test_manifest.json')
    refuse(f.args)
    other = f.output.parent / 'retry'
    f.args[-2] = str(other)
    refuse(f.args)
    assert not other.exists()


def test_evaluate_train_only_fixed_routes_exclusions_and_bounds(fixture, monkeypatch):
    f = fixture
    inputs = once._verify(f.lock, f.paths['labels_combined'])
    hashes = dict(f.lock['input_sha256'])
    train, test, _, _ = once._panels(f.lock, inputs, hashes)
    cache = once._cache(train, test, hashes)
    fitted, routed = [], {}

    def build(name, **kwargs):
        assert kwargs['seed'] == 42 and kwargs['r3_head'] == 'logreg' and kwargs['embed_encoder'] is None
        routed[name] = []

        class Router:
            def fit(self, train):
                assert train.split.eq('train').all() and train.id.tolist() == [r['id'] for r in f.train]
                fitted.append(name)

            def route(self, questions, tau):
                assert tau == .5 and len(questions) == 1
                routed[name].extend(questions)
                if questions[0] == f.heldout[3]['question']:
                    return [{'R1_tree': 1, 'R2_tfidf_binary': 1, 'R2_tfidf_multiclass': 2}.get(name, 0)]
                return [0]

        return Router(), None, False

    monkeypatch.setattr(once.diag, '_build_router_for_name', build)
    tables = once._evaluate(train, test, cache, f.lock['primary_router'])
    assert fitted == list(once.diag.ROUTERS[1:])  # R1_rule is stateless.
    assert list(routed) == list(once.diag.ROUTERS)
    assert all(qs == [r['question'] for r in f.heldout[3:6]] for qs in routed.values())
    routers = tables[once.TABLE].set_index('router')
    assert routers.index[routers.is_primary].tolist() == ['R1_tree']  # Not the best on this test.
    assert routers.cost_usd.isna().all() and routers.assigned_n.eq(3).all()
    primary = routers.loc['R1_tree']
    assert primary.observed_n == 2 and primary.observed_accuracy == primary.lower_bound == 0
    assert primary.upper_bound == pytest.approx(1 / 3)
    pairs = tables['test_pairwise_bounds.csv']
    assert len(pairs) == 10 and pairs.assigned_n.eq(3).all()
    pairs = pairs.set_index(['router_a', 'router_b'])
    cols = ['same_tier_skipped_n', 'delta_lower_count', 'delta_upper_count']
    assert tuple(pairs.loc[('R1_rule', 'R1_tree'), cols]) == (0, 0, 1)
    assert tuple(pairs.loc[('R1_tree', 'R2_tfidf_binary'), cols]) == (1, 0, 0)
    assert tuple(pairs.loc[('R1_tree', 'R2_tfidf_multiclass'), cols]) == (0, -1, 1)


def test_bad_destination_precedes_fit(fixture, monkeypatch):
    save(fixture.output.parent / 'file', b'not a directory')
    fixture.args[-2] = str(fixture.output.parent / 'file/results')
    monkeypatch.setattr(once, '_evaluate', lambda *a: pytest.fail('evaluated'))
    refuse(fixture.args)
    assert not (once.LOCK.parent / once.STARTED).exists()


def test_overlong_destination_rejected_before_start(fixture, monkeypatch, capsys):
    parent = fixture.output.parent
    name_max = os.pathconf(parent, 'PC_NAME_MAX')
    fixture.args[-2] = str(parent / ('x' * (name_max + 1)))
    monkeypatch.setattr(once, '_evaluate', lambda *a: pytest.fail('evaluated'))
    refuse(fixture.args)
    assert capsys.readouterr() == ('', 'E_OUTPUT\n')
    assert not (once.LOCK.parent / once.STARTED).exists()
    assert not list(parent.glob('.test-once-*'))


@pytest.mark.parametrize('fault', ['fit', 'io', 'corrupt', 'conflict', 'receipt'])
def test_consumed_even_after_failure(fixture, monkeypatch, fault, capsys):
    f = fixture
    calls = []
    evaluate, write = once._evaluate, once._write_exclusive
    started = once.LOCK.parent / once.STARTED

    def count(*args):
        calls.append(json.loads(started.read_bytes()))
        if fault == 'fit':
            raise RuntimeError('SENTINEL')
        if fault == 'conflict':
            f.output.mkdir()  # Even an empty destination must not be replaced.
        return evaluate(*args)

    def inject(path, data):
        if fault == 'io' and path.name == 'test_pairwise_bounds.csv':
            raise OSError('SENTINEL')
        if fault == 'receipt' and path.name == '.' + once.DONE + '.tmp':
            raise OSError('SENTINEL')
        write(path, b'corrupt' if fault == 'corrupt' and path.name == once.TABLE else data)

    monkeypatch.setattr(once, '_evaluate', count)
    monkeypatch.setattr(once, '_write_exclusive', inject)
    refuse(f.args)
    assert capsys.readouterr().err == ('E_EVALUATE\n' if fault == 'fit' else 'E_PUBLISH\n')
    assert not (once.LOCK.parent / once.DONE).exists()
    assert not (f.output / once.DONE).exists()
    stage = Path(calls[0]['stage'])
    if fault == 'receipt':
        assert {p.name for p in f.output.iterdir()} == {once.TABLE, 'test_pairwise_bounds.csv', 'test_manifest.json'}
    else:
        assert stage.is_dir()
        if fault == 'conflict':
            assert not list(f.output.iterdir()) and (stage / 'test_manifest.json').exists()
        else:
            assert not f.output.exists()
        if fault == 'io':
            assert {p.name for p in stage.iterdir()} == {once.TABLE}
    f.args[-2] = str(f.output.parent / 'retry')
    refuse(f.args)
    assert len(calls) == 1 and started.is_file()


@pytest.mark.parametrize('error', [ValueError, RuntimeError])
def test_cli_redacts_record_errors(fixture, monkeypatch, capsys, error):
    def fail(lock, inputs, hashes):
        record = once._index(inputs['cascade_export'])['a']
        raise error('SENTINEL ' + record['id'])

    monkeypatch.setattr(once, '_panels', fail)
    refuse(fixture.args)
    assert capsys.readouterr() == ('', 'E_PANELS\n')
    assert not (once.LOCK.parent / once.STARTED).exists()


@pytest.mark.parametrize('module, name', [
    (once.val, '_route'), (once.diag, 'validate_train'),
    (once.diag, '_build_router_for_name'), (once.diag, '_assert_disjoint_groups'),
    (once.cascade, '_heldout_rows'), (once.cascade, '_validate_val_label'), (once, '_record_status'),
])
def test_in_memory_change_rejected(fixture, monkeypatch, module, name, capsys):
    monkeypatch.setattr(module, name, lambda *a: pytest.fail('modified function ran'))
    with pytest.raises(ValueError, match='In-memory script mismatch'):
        once._check_code()
    monkeypatch.setattr(once, '_panels', lambda *a: pytest.fail('validation started'))
    refuse(fixture.args)
    assert capsys.readouterr() == ('', 'E_INPUTS\n')
    assert not (once.LOCK.parent / once.STARTED).exists()


@pytest.mark.parametrize('name', ['_build_router_for_name', '_assert_disjoint_groups'])
def test_imported_code_change_after_validation_rejected(fixture, monkeypatch, name, capsys):
    cache = once._cache

    def change_code(*args):
        result = cache(*args)
        fn = getattr(once.diag, name)
        # Same callable, distinct code object, even if structurally equal.
        monkeypatch.setattr(fn, '__code__', fn.__code__.replace())
        return result

    monkeypatch.setattr(once, '_cache', change_code)
    monkeypatch.setattr(once, '_evaluate', lambda *a: pytest.fail('evaluated'))
    refuse(fixture.args)
    assert capsys.readouterr() == ('', 'E_CACHE\n')
    assert not (once.LOCK.parent / once.STARTED).exists()
