"""Build the offline C3 invocation plan from the pinned AP9403 validation packet."""
import json
from hashlib import sha256
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1] / 'data/processed/audits/2026-12-26'
INPUT = ROOT / 'chain-hard-val'
OUTPUT = ROOT / 'tutor-val-panel'
MANIFEST_SHA256 = 'bc4751979bfb9fbe25a39783fcbee0d896d863555fcbc2da2cd6ff0f7891598d'
SEED = 9981
SIZE = 20
TEXT = {'id', 'group_id', 'source', 'split', 'question', 'gold', 'review_status'}


def _line(row):
    return (json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + '\n').encode()


def _stats(frame):
    labels = frame.label.astype(str)
    return {
        'ids': frame.id.nunique(), 'groups': frame.group_id.nunique(),
        'by_source': frame.source.value_counts().to_dict(),
        'by_label': labels.value_counts().to_dict(),
        'by_source_label': pd.crosstab(frame.source, labels).to_dict('index'),
    }


def _select(rows):
    if len(rows) != 22:
        raise ValueError('Expected 22 AP9403 rows')
    for row in rows:
        if not isinstance(row, dict) or set(row) != TEXT | {'label'}:
            raise ValueError('Invalid question schema')
        if any(not isinstance(row[k], str) or not row[k].strip() for k in TEXT):
            raise ValueError('Invalid text field')
        if row['split'] != 'val' or row['review_status'] != 'not_reviewed':
            raise ValueError('Invalid split or review status')
        if type(row['label']) is not int or row['label'] not in (2, 3):
            raise ValueError('Invalid label')
    frame = pd.DataFrame(rows).sort_values('id').reset_index(drop=True)
    for key in ('id', 'group_id'):
        if frame[key].duplicated().any():
            raise ValueError(f'Duplicate {key}')

    # Hamilton allocation with integer remainders; ties use ascending source, label.
    strata = frame.groupby(['source', 'label'], sort=True)
    scaled = strata.size() * SIZE
    quotas = scaled // len(frame)
    order = (scaled % len(frame)).sort_values(ascending=False, kind='stable').index
    for key in order[:SIZE - quotas.sum()]:
        quotas.at[key] += 1

    def rank(index):
        identity = frame.at[index, 'id']
        return sha256(f'{SEED}:{identity}'.encode()).digest(), identity

    chosen = []
    for key, indices in strata.groups.items():
        chosen.extend(sorted(indices, key=rank)[:quotas.at[key]])
    panel = frame.loc[sorted(chosen)]
    if len(panel) != SIZE or panel.source.nunique() != 4 or set(panel.label) != {2, 3}:
        raise ValueError('Insufficient panel coverage')
    return frame, panel


def prepare(output: Path = OUTPUT) -> dict:
    raw = (INPUT / 'questions.jsonl').read_bytes()
    metadata = (INPUT / 'manifest.json').read_bytes()
    hashes = {'manifest.json': sha256(metadata).hexdigest(),
              'questions.jsonl': sha256(raw).hexdigest()}
    if hashes['manifest.json'] != MANIFEST_SHA256:
        raise ValueError('AP9403 manifest SHA-256 mismatch')
    upstream = json.loads(metadata)
    if hashes['questions.jsonl'] != upstream['output_sha256']['questions.jsonl']:
        raise ValueError('AP9403 questions SHA-256 mismatch')
    frame, panel = _select([json.loads(line) for line in raw.splitlines()])
    before = _stats(frame)
    if any(upstream[k] != value for k, value in before.items()):
        raise ValueError('AP9403 manifest counts mismatch')
    jobs = [{'id': identity, 'config': 'C3', 'mode': mode, 'split': 'val',
             'status': 'not_run', 'review_status': 'not_reviewed'}
            for identity in panel.id for mode in ('full', 'hint')]
    files = {
        'questions.jsonl': b''.join(map(_line, panel.to_dict('records'))),
        'invocations.jsonl': b''.join(map(_line, jobs)),
    }
    manifest = {
        'input_packet': 'AP9403/chain-hard-val', 'input_sha256': hashes,
        'output_sha256': {name: sha256(data).hexdigest() for name, data in files.items()},
        'split': 'val', 'scope': 'val-only', 'review_status': 'not_reviewed',
        'seed': SEED, 'algorithm': 'Hamilton by source x label, ties ascending (source,label); '
        'take lowest (SHA256(UTF8(seed:id)),id) per stratum; emit ascending id',
        'before': before, 'after': _stats(panel), 'invocations': len(jobs),
        'excluded_ids': frame.drop(panel.index).id.tolist(),
    }
    files['manifest.json'] = _line(manifest)
    output.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        path = output / name
        if path.exists() and path.read_bytes() != data:
            raise ValueError(f'Refusing overwrite: {name}')
    for name, data in files.items():
        path = output / name
        if not path.exists():
            with path.open('xb') as stream:
                stream.write(data)
    return manifest


if __name__ == '__main__':
    print(json.dumps(prepare(), sort_keys=True))
