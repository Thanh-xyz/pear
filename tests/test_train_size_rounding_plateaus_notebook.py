"""AP580: saved presentation must bind every requested budget to actual fit IDs."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket

import pytest

from examples.train_size_rounding_plateaus_offline import (
    CASES, FRACTIONS, SEED, build_fixture, run_example,
)

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/train_size_rounding_plateaus_offline.ipynb'
SCHEMA = 'ap580-train-size-rounding-fit-manifest-v1'
LIMITATION = ('Spy router only; synthetic_accuracy=1 is fixed by the evaluator, '
              'not AUC/APGR, model convergence, or evidence of sufficient labels.')


def digest(value):
    # Independent implementation of the documented serialization contract.
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(',', ':'), allow_nan=False).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def saved_provenance(notebook):
    matches = [out['data']['application/json']
               for cell in notebook['cells'] if cell['cell_type'] == 'code'
               for out in cell.get('outputs', [])
               if out.get('data', {}).get('application/json', {}).get('schema') == SCHEMA]
    assert len(matches) == 1, 'Exactly one AP580 provenance output required'
    return matches[0]


def assert_saved_contract(notebook):
    code = [c for c in notebook['cells'] if c['cell_type'] == 'code']
    assert [c['execution_count'] for c in code] == list(range(1, len(code) + 1))
    assert all(c['outputs'] for c in code)
    assert not any(o['output_type'] == 'error' for c in code for o in c['outputs'])
    saved = saved_provenance(notebook)
    assert set(saved) == {'schema', 'limitation', 'report'}
    assert saved['limitation'] == LIMITATION
    report = saved['report']
    assert report == run_example()
    assert report['seed'] == SEED == 42
    assert report['fractions'] == list(FRACTIONS) == [0.1, 0.2, 0.25, 0.5, 1.0]
    assert report['synthetic_only'] is True
    assert set(report['cases']) == set(CASES)
    evaluation_hashes = set()
    for name, distinct in zip(CASES, (3, 5, 3), strict=True):
        case = report['cases'][name]
        train, evaluation = build_fixture(CASES[name])
        assert case['fixture_sha256'] == digest({
            'train': train.to_dict('records'), 'evaluation': evaluation.to_dict('records')})
        rows, captures = case['manifests'], case['captures']
        assert len(rows) == len(captures) == case['n_fit_calls'] == 5
        assert [r['requested_fraction'] for r in rows] == list(FRACTIONS)
        seen, previous_groups, previous_rows = {}, set(), set()
        for index, (row, capture) in enumerate(zip(rows, captures, strict=True)):
            groups, members = row['group_ids'], row['row_members']
            assert groups == sorted({m['group_id'] for m in members})
            assert members == sorted(members, key=lambda m: m['id'])
            assert len({m['id'] for m in members}) == len(members)
            assert groups == capture['group_ids']
            assert members == capture['row_members']
            assert row['group_members_sha256'] == capture['group_members_sha256'] == digest(groups)
            assert row['row_members_sha256'] == capture['row_members_sha256'] == digest(members)
            assert row['n_train_groups'] == capture['n_train_groups'] == len(groups)
            assert row['n_train_rows'] == capture['n_train_rows'] == len(members)
            expected_members = train.loc[train.group_id.isin(groups), ['id', 'group_id']]
            assert members == sorted(expected_members.to_dict('records'), key=lambda m: m['id'])
            group_set = set(groups)
            row_set = {(m['id'], m['group_id']) for m in members}
            assert previous_groups <= group_set
            assert previous_rows <= row_set
            previous_groups, previous_rows = group_set, row_set
            # Identity of ID/group pairs, not equal metrics or rounded counts.
            identity = frozenset(row_set)
            first = seen.setdefault(identity, index)
            assert row['same_members_as_index'] == (first if first != index else None)
            assert row['repeated_membership'] is (first != index)
            assert row['evaluation_sha256'] == digest(evaluation.to_dict('records'))
            evaluation_hashes.add(row['evaluation_sha256'])
            assert row['synthetic_accuracy'] == 1.0
        assert case['n_distinct_memberships'] == len(seen) == distinct
    assert len(evaluation_hashes) == 1
    # A fixed metric is explicitly NOT used to infer repeated training membership.
    assert not any(r['repeated_membership'] for r in report['cases']['large_equal']['manifests'])


def test_saved_output_matches_actual_fit_manifest():
    assert_saved_contract(json.loads(NOTEBOOK.read_text(encoding='utf-8')))


def test_clean_namespace_execution_network_denied(monkeypatch, tmp_path):
    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden in AP580 notebook')
    for obj, attr in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                      (socket, 'create_connection'), (socket, 'getaddrinfo')):
        monkeypatch.setattr(obj, attr, denied)
    # Explicit cwd and fresh namespace: no state inherited from earlier cells/runs.
    monkeypatch.chdir(ROOT)
    namespace, captured = {}, []
    import IPython.display
    from IPython.core.interactiveshell import InteractiveShell
    formatter = InteractiveShell.instance().display_formatter

    def capture(obj):
        captured.append(formatter.format(obj)[0])

    monkeypatch.setattr(IPython.display, 'display', capture)
    notebook = json.loads(NOTEBOOK.read_text(encoding='utf-8'))
    for cell in notebook['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), namespace)
    assert namespace['provenance'] == saved_provenance(notebook)
    expected_displays = [o['data'] for c in notebook['cells'] if c['cell_type'] == 'code'
                         for o in c['outputs'] if o['output_type'] == 'display_data']
    # Compare rendered tables too: a truthful JSON must not hide stale budget tables.
    # JSON's text/plain is an address-bearing IPython object repr, not stable data.
    def stable(data):
        # nbformat stores multiline MIME text as line arrays on disk.
        return {k: ''.join(v) if isinstance(v, list) and k.startswith('text/') else v
                for k, v in data.items() if k != 'text/plain'}
    assert [stable(d) for d in captured] == [stable(d) for d in expected_displays]
    assert len(namespace['table']) == 15


@pytest.mark.parametrize('fault', [
    'group_membership', 'row_membership', 'evaluation_hash', 'distinct_count',
    'same_members_as_index', 'missing_budget', 'fit_calls', 'fixture_hash',
    'seed', 'metric_claim', 'rendered_table',
])
def test_tampered_output_rejected(fault, monkeypatch):
    notebook = deepcopy(json.loads(NOTEBOOK.read_text(encoding='utf-8')))
    saved = saved_provenance(notebook)
    case = saved['report']['cases']['small_equal']
    if fault == 'group_membership':
        case['manifests'][0]['group_ids'][0] = 'train-substitution'
    elif fault == 'row_membership':
        case['manifests'][0]['row_members'][0]['group_id'] = 'train-substitution'
    elif fault == 'evaluation_hash':
        case['manifests'][0]['evaluation_sha256'] = 'tampered'
    elif fault == 'distinct_count':
        case['n_distinct_memberships'] = 5
    elif fault == 'same_members_as_index':
        case['manifests'][1]['same_members_as_index'] = None
    elif fault == 'missing_budget':
        case['manifests'].pop(1)
    elif fault == 'fit_calls':
        case['n_fit_calls'] = 3
    elif fault == 'fixture_hash':
        case['fixture_sha256'] = 'tampered'
    elif fault == 'seed':
        saved['report']['seed'] = 7
    elif fault == 'metric_claim':
        saved['limitation'] = 'Model converged; enough labels.'
    else:
        # Rendered-table corruption is covered in clean execution parity, not JSON.
        first = next(o for c in notebook['cells'] for o in c.get('outputs', [])
                     if 'text/html' in o.get('data', {}))
        first['data']['text/html'] = '<table>tampered</table>'
        monkeypatch.setattr(json, 'loads', lambda *a, **k: notebook)
        with pytest.raises(AssertionError):
            test_clean_namespace_execution_network_denied(monkeypatch, None)
        return
    with pytest.raises(AssertionError):
        assert_saved_contract(notebook)
