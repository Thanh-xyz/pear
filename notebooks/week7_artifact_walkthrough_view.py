"""Synthetic-only Week 7 orchestration and artifact reconciliation (no metrics reimplementation)."""
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from scripts.run_week7_analysis import run_week7_analysis

SEED = 694


def build_bundle(workspace):
    workspace = Path(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    dataset, labels = [], []
    patterns = ('Tính tổng đơn giản', 'Giải phương trình bậc nhất',
                'Tính tích phân nâng cao', 'Chứng minh bất đẳng thức khó')
    for split, count in [('train', 48), ('val', 16)]:
        for i in range(count):
            label = i % 4
            common = dict(id=f'synthetic-{split}-{i:03d}', split=split,
                          group_id=f'synthetic-group-{split}-{i:03d}',
                          source=f'synthetic-source-{(i // 4) % 3}')
            dataset.append(dict(common, question=f'{patterns[label]} {i + 17 + (1000 if split == "val" else 0)} và {i + 31}',
                                gold=str(i)))
            correctness = [label <= tier for tier in range(3)]
            if split == 'val' and i == 0:
                correctness = [True, False, False]
            labels.append(dict(common, label_status='assigned', label=str(label),
                               correct_local=correctness[0], correct_flash=correctness[1],
                               correct_pro=correctness[2], cost_usd_local=0.0,
                               cost_usd_flash=0.001, cost_usd_pro=0.004))
    paths = [workspace / 'synthetic_dataset.jsonl', workspace / 'synthetic_labels.jsonl']
    for path, rows in zip(paths, [dataset, labels]):
        path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows),
                        encoding='utf-8')
    return paths


def collect(workspace):
    workspace = Path(workspace).resolve()
    dataset, labels = build_bundle(workspace / 'bundle')
    out = workspace / 'orchestrator'
    rc, result = run_week7_analysis(dataset_path=dataset, labels_path=labels,
                                    eval_split='val', out_dir=out, seed=SEED)
    assert rc == 0 and result['status'] == 'COMPLETED', result
    return out


def verify(out):
    """Reconcile serialized outputs and input bytes, never recompute routing rules."""
    out = Path(out).resolve()
    manifest_path = out / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    assert manifest['eval_split'] == 'val'
    assert manifest['evaluation_scope'] == 'validation_diagnostic'
    assert manifest['ablation_scope'] == 'validation_diagnostic'
    assert manifest['seed'] == SEED and manifest['group_disjoint_verified']
    for kind in ('dataset', 'labels'):
        assert sha256(Path(manifest[f'{kind}_path']).read_bytes()).hexdigest() == manifest[f'{kind}_sha256']
    inventory = []
    for key, entry in manifest['artifacts'].items():
        path = (out / entry['relative_path']).resolve()
        assert path.parent == out and path == Path(entry['path']).resolve()
        raw = path.read_bytes()
        digest = sha256(raw).hexdigest()
        assert digest == entry['sha256'], f'hash mismatch: {path.name}'
        assert len(raw) == entry['bytes']
        if path.suffix == '.png':
            assert raw.startswith(b'\x89PNG\r\n\x1a\n')
            assert all(entry.get(field) for field in ('caption', 'xlabel', 'ylabel'))
        inventory.append(dict(artifact=key, path=entry['relative_path'],
                              type=path.suffix[1:], bytes=len(raw), sha256=digest))
    inventory.append(dict(artifact='manifest', path='manifest.json', type='json',
                          bytes=manifest_path.stat().st_size,
                          sha256=sha256(manifest_path.read_bytes()).hexdigest()))
    inventory = pd.DataFrame(inventory)
    cm = pd.read_csv(out / 'confusion_matrix.csv', index_col=0)
    sources = pd.read_csv(out / 'route_errors_by_source.csv')
    summary = json.loads((out / 'error_analysis_summary.json').read_text())
    assert summary['evaluation_scope'] == manifest['evaluation_scope']
    assert summary['confusion']['n_total'] == manifest['n_eval_rows'] == 16
    assert int(cm.to_numpy().sum()) == summary['confusion']['n_valid']
    assert sources.n_total.sum() == manifest['n_eval_rows']
    assert sources.n_valid.sum() == summary['route_errors_overall']['n_valid']
    assert summary['route_errors_overall'] == manifest['error_analysis_overall']
    packets = []
    for name in ('error_samples_under_route.csv', 'error_samples_over_route.csv',
                 'non_monotonic_cases.csv'):
        frame = pd.read_csv(out / name)
        assert frame.review_status.eq('not_reviewed').all()
        assert frame.split.eq('val').all()
        packets.append(dict(packet=name, selected_rows=len(frame),
                            review_status='not_reviewed', human_reviewed_rows=0))
    scope = pd.DataFrame([dict(evaluation_scope=manifest['evaluation_scope'],
                               train_rows=manifest['n_train_rows'],
                               train_groups=manifest['n_train_groups'],
                               val_rows=manifest['n_eval_rows'],
                               val_groups=manifest['n_eval_groups'],
                               confusion_valid_pairs=int(cm.to_numpy().sum()),
                               route_valid_pairs=int(sources.n_valid.sum()), seed=SEED)])
    assert scope.train_rows.iloc[0] == scope.train_groups.iloc[0] == 48
    assert scope.val_groups.iloc[0] == 16
    return manifest, inventory, scope, cm, sources, pd.DataFrame(packets)
