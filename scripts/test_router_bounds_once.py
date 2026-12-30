"""One-shot offline test of the frozen validation routers. No selection or encoding."""
from __future__ import annotations

import argparse
import ctypes
import fcntl
import json
import os
import sys
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import mkdtemp
from types import ModuleType, SimpleNamespace

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from scripts import cascade_val_panel as cascade
from scripts.run_heldout_eval import _record_status


# Bootstrap pins from the frozen lock. Never import either script via sys.modules
# or a .pyc. _verify also requires the authenticated lock to agree with these.
SCRIPT_PINS = {
    'val_router_diagnostics_script': 'cc528bd12a7efee2492def01e7e12d32d80eda16f27d03e1e50216f9f69a479b',
    'val_router_bounds_script': '12ed804f4d5c479c486d205fe4b990811b11c19fa5675cae0569519f51e485b1',
}


def _load_pinned(name, diagnostics=None):
    path = ROOT / 'scripts' / (name + '.py')
    source = path.read_bytes()
    if sha256(source).hexdigest() != SCRIPT_PINS[name + '_script']:
        raise ValueError('Script pin mismatch')
    module = ModuleType('scripts.' + name)
    module.__file__ = str(path)
    module.__package__ = 'scripts'
    if diagnostics is not None:
        # Bind the bounds module's import to our private verified diagnostics,
        # without mutating the process-wide scripts package or import cache.
        def pinned_import(name, globals=None, locals=None, fromlist=(), level=0):
            if name == 'scripts' and fromlist == ('val_router_diagnostics',):
                return SimpleNamespace(val_router_diagnostics=diagnostics)
            return __import__(name, globals, locals, fromlist, level)

        module.__dict__['__builtins__'] = dict(vars(sys.modules['builtins']), __import__=pinned_import)
    exec(compile(source, str(path), 'exec', dont_inherit=True), vars(module))
    return module


def _code_snapshot():
    # Include imported bindings: the router factory and split guard are not
    # defined in diag, but are just as critical as its own functions.
    bindings = {(module, name): fn for module in (diag, val)
                for name, fn in vars(module).items() if callable(fn)}
    bindings[cascade, '_heldout_rows'] = cascade._heldout_rows
    bindings[cascade, '_validate_val_label'] = cascade._validate_val_label
    bindings[__name__, '_record_status'] = _record_status
    return {key: (fn, getattr(fn, '__code__', None)) for key, fn in bindings.items()}


def _check_code():
    current = _code_snapshot()
    if (val.diag is not diag or current.keys() != _PINNED_CODE.keys()
            or any(current[key][0] is not fn or current[key][1] is not code
                   for key, (fn, code) in _PINNED_CODE.items())):
        raise ValueError('In-memory script mismatch')


try:
    diag = _load_pinned('val_router_diagnostics')
    val = _load_pinned('val_router_bounds', diag)
    _PINNED_CODE = _code_snapshot()
    _check_code()
except Exception:
    if __name__ == '__main__':
        raise SystemExit('E_CODE') from None
    raise

LOCK = diag.OUTPUT.parent / 'heldout/test-once-lock.json'
LOCK_SHA = '6130ddcbe4cefb71a379b19f6546ba59837386d5cda1312acd0d881fe38cbdf3'
TRAIN_N = 724
STARTED = 'TEST_ONCE_STARTED.json'
DONE = 'TEST_ONCE_DONE.json'
TABLE = 'test_router_bounds.csv'


def _inputs(labels):
    return {
        'labels_combined': labels,
        'cascade_export': diag.EXPORT,
        'val_router_bounds_csv': val.OUTPUT / 'router_bounds.csv',
        'val_pairwise_bounds_csv': val.OUTPUT / 'pairwise_bounds.csv',
        'val_router_diagnostics_csv': diag.OUTPUT / 'routers.csv',
        'val_router_diagnostics_script': Path(diag.__file__),
        'val_router_bounds_script': Path(val.__file__),
    }


def _verify(lock, labels):
    _check_code()
    primary = lock['primary_router']
    if (lock['train_only_fit'] is not True or lock['allow_labeled_subset'] is not True
            or not lock['seed'] == diag.SEED == 42
            or not lock['diagnostic_threshold'] == diag.TAU == 0.5
            or primary not in diag.ROUTERS
            or sorted(lock['secondary_routers_reported_not_selected']) != sorted(set(diag.ROUTERS) - {primary})):
        raise ValueError('Frozen router configuration mismatch')
    paths = _inputs(labels)
    pins = lock['input_sha256']
    if paths.keys() != pins.keys() or any(pins[k] != v for k, v in SCRIPT_PINS.items()):
        raise ValueError('Missing or unexpected input pin')
    # Parse only the exact bytes verified here, never a second read of the labels.
    return {key: diag.checked_bytes(path, pins[key]) for key, path in paths.items()}


def _index(raw):
    rows = {}
    for line in raw.splitlines():
        row = json.loads(line)
        identifier = row['id']
        if not isinstance(identifier, str) or not identifier.strip() or identifier in rows:
            raise ValueError('Invalid or duplicate ID')
        rows[identifier] = row
    return rows


def _panels(lock, inputs, hashes):
    val_raw = (LOCK.parent / 'out/val_lock.json').read_bytes()
    prior = json.loads(val_raw)
    if (prior['labels_sha256'] != hashes['labels_combined'] or prior['allow_labeled_subset'] is not True):
        raise ValueError('Validation lock mismatch')
    hashes.update(val_lock=sha256(val_raw).hexdigest(), train=diag.TRAIN_SHA,
                  dataset=prior['dataset_sha256'], plan=cascade.PLAN_SHA256)
    parent_raw = diag.checked_bytes(diag.DATASET, hashes['dataset'])
    plan = json.loads(diag.checked_bytes(diag.PLAN, hashes['plan']))
    # Also checks the signed parent/view identities, ID uniqueness and group isolation
    # across all three splits (including excluded rows).
    heldout = cascade._heldout_rows(parent_raw, plan)
    parent = _index(parent_raw)
    labels = _index(inputs['labels_combined'])
    export = _index(inputs['cascade_export'])
    train_rows = _index(diag.checked_bytes(diag.TRAIN, hashes['train']))
    if (len(train_rows) != TRAIN_N or export.keys() != heldout.keys()
            or labels.keys() - parent.keys() or heldout.keys() - labels.keys()
            or train_rows.keys() - labels.keys()):
        raise ValueError('Unexpected train count or ID coverage')
    for key, row in labels.items():
        if any(k in row and row[k] != parent[key][k] for k in ('split', 'group_id')):
            raise ValueError('Label identity mismatch')
        if key in train_rows and row['label'] != train_rows[key]['label']:
            raise ValueError('Train label mismatch')

    train = pd.DataFrame(train_rows.values())
    identities = pd.DataFrame(heldout.values())[['id', 'split', 'group_id']]
    diag.validate_train(train, parent, identities[identities.split == 'val'])
    diag._assert_disjoint_groups(train, identities[identities.split == 'test'])
    excluded = {'val': [], 'test': []}
    assigned = []
    for key, identity in heldout.items():
        split = identity['split']
        row, rec = labels[key], export[key]
        if _record_status(row) != rec['status'] or row.get('label') != rec['label']:
            raise ValueError('Combined/cascade assignment mismatch')
        if rec['status'] != 'assigned':
            excluded[split].append(key)
        if split != 'test':
            continue
        cascade._validate_val_label(rec)  # Split-independent cascade slot invariants.
        if rec['status'] == 'assigned':
            if any(row[f'correct_{t}'] is not rec[f'correct_{t}'] for t in diag.TIERS):
                raise ValueError('Combined/cascade correctness mismatch')
            assigned.append({**{k: identity[k] for k in ('id', 'split', 'question', 'group_id')},
                             **{k: rec[k] for k in cascade.LABEL_FIELDS}})

    # The heldout lock hashes BOTH sorted lists together, not the test list alone.
    for ids in excluded.values():
        ids.sort()
    digest = sha256(json.dumps(excluded, sort_keys=True).encode()).hexdigest()
    expected = lock['test_expected']
    if (digest != prior['excluded_unknown_ids_sha256']
            or digest != expected['excluded_ids_sha256_expected'].split()[-1]
            or len(excluded['test']) != expected['excluded_unknown']
            or len(assigned) != expected['assigned'] or not assigned):
        raise ValueError('Excluded IDs or assigned counts differ from lock')
    return train, pd.DataFrame(assigned), excluded, digest


def _cache(train, test, hashes):
    hashes['emb_manifest'] = diag.BGE_MANIFEST_SHA
    meta = json.loads(diag.checked_bytes(diag.BGE / 'emb_manifest.json', hashes['emb_manifest']))
    if meta['model_name'] != 'BAAI/bge-m3':
        raise ValueError('Unexpected embedding model')

    def artifact(name):
        hashes[name] = meta['artifacts'][name]['sha256']
        return diag.checked_bytes(diag.BGE / name, hashes[name])

    ids = json.loads(artifact('emb_bge-m3_ids.json'))
    matrix = np.load(BytesIO(artifact('emb_bge-m3.npy')), allow_pickle=False)
    selected = pd.concat([df[['id', 'question']] for df in (train, test)])
    if (not isinstance(ids, list) or not all(isinstance(i, str) and i for i in ids)
            or len(set(ids)) != len(ids) or matrix.shape != (len(ids), 1024)
            or selected.question.duplicated().any() or set(selected.id) - set(ids)):
        raise ValueError('Missing or ambiguous cached BGE vectors')
    positions = {key: i for i, key in enumerate(ids)}
    vectors = matrix[[positions[i] for i in selected.id]]
    if not np.isfinite(vectors).all():
        raise ValueError('Nonfinite embeddings')
    return dict(zip(selected.question, vectors, strict=True))


def _evaluate(train, test, cache, primary):
    if not test.split.eq('test').all() or not test.status.eq('assigned').all():
        raise ValueError('Expected assigned test only')
    with threadpool_limits(limits=1):
        predictions = {name: val._route(name, train, test[['question']], cache, 'logreg')
                       for name in diag.ROUTERS}
    # Both pinned arithmetic helpers guard split == 'val'. Adapt a private metric
    # copy only AFTER routing; neither the real split nor fitting sees this alias.
    routers, pairs = val.bounds(test.assign(split='val'), predictions)
    routers['is_primary'] = routers.router.eq(primary)
    routers['observed_accuracy'] = routers.observed_correct / routers.observed_n.where(routers.observed_n > 0)
    routers['observed_coverage'] = routers.observed_n / routers.assigned_n
    routers['cost_usd'] = None
    return {TABLE: routers, 'test_pairwise_bounds.csv': pairs}


def _sync_dir(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_exclusive(path, data):
    with path.open('xb') as stream:  # O_CREAT | O_EXCL, including STARTED
        if stream.write(data) != len(data):
            raise OSError('Short write')
        stream.flush()
        os.fsync(stream.fileno())
    _sync_dir(path.parent)


def _json_bytes(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()


def _rename_noreplace(src, dst):
    # Linux renameat2(AT_FDCWD, ..., AT_FDCWD, ..., RENAME_NOREPLACE).
    # Never fall back to a racy existence check followed by os.rename.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(-100, os.fsencode(src), -100, os.fsencode(dst), 1) != 0:
        raise OSError(ctypes.get_errno(), 'Cannot publish')
    _sync_dir(dst.parent)


def _prepare_stage(output):
    if (output.name in (STARTED, DONE, TABLE)
            or any(os.path.lexists(base / name) for base in (LOCK.parent, LOCK.parent / 'out', output.parent)
                   for name in (STARTED, TABLE, DONE))):
        raise ValueError('Output exists or test already consumed')
    if not sys.platform.startswith('linux') or not hasattr(ctypes.CDLL(None), 'renameat2'):
        raise OSError('Atomic no-replace unavailable')
    output.parent.mkdir(parents=True, exist_ok=True)
    # lexists also returns False for invalid names (e.g. ENAMETOOLONG).
    # Only ENOENT is safe; lstat also rejects a dangling symlink as occupied.
    try:
        output.lstat()
    except FileNotFoundError:
        pass
    else:
        raise ValueError('Output already exists')
    stage = Path(mkdtemp(prefix='.test-once-', dir=output.parent))
    _sync_dir(output.parent)
    return stage


def _publish(stage, output, tables, manifest):
    if set(tables) != {TABLE, 'test_pairwise_bounds.csv'}:
        raise ValueError('Incomplete tables')
    files = {name: table.to_csv(index=False, na_rep='null', lineterminator='\n').encode()
             for name, table in tables.items()}
    manifest['output_sha256'] = {name: sha256(data).hexdigest() for name, data in files.items()}
    files['test_manifest.json'] = _json_bytes(manifest)
    for name, data in files.items():
        _write_exclusive(stage / name, data)
    if ({p.name for p in stage.iterdir()} != files.keys()
            or any(diag.digest(stage / name) != sha256(data).hexdigest() for name, data in files.items())):
        raise ValueError('Staged output mismatch')
    _rename_noreplace(stage, output)
    # After rename, the complete directory itself is the recovery copy. No
    # reader can see a DONE receipt for partial tables or a missing manifest.
    done = _json_bytes({'lock_sha256': LOCK_SHA, 'output_dir': str(output.resolve()),
                        'manifest_sha256': sha256(files['test_manifest.json']).hexdigest()})
    for base in (output, LOCK.parent):
        tmp = base / ('.' + DONE + '.tmp')
        _write_exclusive(tmp, done)
        _rename_noreplace(tmp, base / DONE)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, 'E_ARGS\n')


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--lock', type=Path, required=True)
    parser.add_argument('--labels', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--confirm-test-once', action='store_true', required=True)
    phase = 'E_ARGS'
    try:
        args = parser.parse_args(argv)
        phase = 'E_LOCK'
        if args.lock.resolve() != LOCK.resolve():
            raise ValueError('Expected the frozen test-once lock path')
        with LOCK.open('rb') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            raw = handle.read()
            if sha256(raw).hexdigest() != LOCK_SHA:
                raise ValueError('Frozen lock SHA-256 mismatch')
            lock = json.loads(raw)
            phase = 'E_OUTPUT'
            output = args.output_dir
            stage = _prepare_stage(output)
            try:
                phase = 'E_INPUTS'
                inputs = _verify(lock, args.labels)
                hashes = dict(lock['input_sha256'], test_router_bounds_script=diag.digest(Path(__file__)))
                phase = 'E_PANELS'
                train, test, excluded, digest = _panels(lock, inputs, hashes)
                phase = 'E_CACHE'
                cache = _cache(train, test, hashes)
                _check_code()
            except Exception:
                stage.rmdir()  # Only before consumption, while still empty.
                raise
            # From this point on, never remove evidence or automatically retry.
            # A crash or failed publish requires manual recovery, not another fit.
            phase = 'E_STARTED'
            _write_exclusive(LOCK.parent / STARTED, _json_bytes({
                'lock_sha256': LOCK_SHA, 'output_dir': str(output.resolve()), 'stage': str(stage.resolve())}))
            phase = 'E_EVALUATE'
            tables = _evaluate(train, test, cache, lock['primary_router'])
            phase = 'E_PUBLISH'
            _publish(stage, output, tables, {
                'mode': 'offline_test_once_bounds', 'lock_sha256': LOCK_SHA, 'input_sha256': hashes,
                'seed': diag.SEED, 'diagnostic_threshold': diag.TAU, 'r3_head': 'logreg',
                'r3_vectors': 'BAAI/bge-m3 cached only', 'train_only_fit': True,
                'primary_router': lock['primary_router'], 'routers': diag.ROUTERS,
                'secondary_routers_reported_not_selected': lock['secondary_routers_reported_not_selected'],
                'selection_on_test': False, 'train_assigned': len(train), 'test_assigned': len(test),
                'test_excluded': len(excluded['test']), 'excluded_unknown_ids_sha256': digest,
                'cost_usd': None, 'bounds': 'Assigned test only; skipped outcomes unknown. Delta = A minus B.',
            })
    except (Exception, KeyboardInterrupt):
        parser.exit(1, phase + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
