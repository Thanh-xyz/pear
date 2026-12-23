"""AP117 UI contract, denying network, credentials and real-data access."""
import builtins
import copy
import hashlib
import io
import json
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/58_chain_step_accounting_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    ns = {'__name__': '__main__'}
    output = tmp_path_factory.mktemp('ap117')
    original_import = builtins.__import__
    def guarded_import(name, *args, **kwargs):
        if name.split('.')[0] in {'requests','httpx','openai','datasets','transformers','torch'}:
            raise AssertionError(f'Forbidden backend {name}')
        return original_import(name, *args, **kwargs)
    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden')
    def guard_open(original):
        def guarded(file, mode='r', *args, **kwargs):
            if isinstance(file, (str, Path)):
                path = Path(file).resolve()
                if path.is_relative_to(ROOT / 'data') or path.name.startswith('.env') or '.secrets' in path.parts:
                    raise AssertionError(f'Real data / secret access forbidden: {path}')
            return original(file, mode, *args, **kwargs)
        return guarded
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(ROOT)
        patch.setattr(builtins, '__import__', guarded_import)
        patch.setattr(builtins, 'open', guard_open(builtins.open))
        patch.setattr(io, 'open', guard_open(io.open))
        for name in ('connect','connect_ex'):
            patch.setattr(socket.socket, name, denied)
        for name in ('create_connection','getaddrinfo'):
            patch.setattr(socket, name, denied)
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
                if 'ARTIFACT = ROOT' in cell.source:
                    ns['ARTIFACT'] = output
    return ns


def select(ns, split, config, mode='<none>'):
    return ns['filter_scope'](ns['scope_table'], split, config, mode).iloc[0]


def test_reference_accounting(executed):
    ns = executed
    assert ns['summary']['n_records'] == 8 and ns['summary']['n_trace_calls'] == 21
    assert len(ns['scope_table']) == 8
    c2 = select(ns, 'val', 'C2')
    assert c2['cost_usd.strict_total'] == 6 and c2['latency_s.strict_total'] == 6
    mix = select(ns, 'val', 'C2-mix')
    assert mix['cost_usd.strict_total'] == 11
    assert mix['n_error_calls'] == 1 and mix['n_retry_calls'] == 2
    assert mix['output_tokens.strict_total'] == 20 and mix['thinking_tokens.strict_total'] == 25
    assert ns['scope_table']['cost_usd.known_subtotal'].sum() == 40
    retry = ns['filter_scope'](ns['retry_table'], 'val', 'C2-mix', '<none>')
    assert retry.loc[retry.is_retry, 'cost_usd.strict_total'].item() == 5
    verify = ns['selected_steps'].query("step == 'verify'").iloc[0]
    assert verify['cost_usd.share_of_scope'] == pytest.approx(2/11)
    assert set(ns['step_table'].step) == {'analyze','solve','verify','tutor'}


def test_zero_missing_incomplete_mismatch(executed):
    ns = executed
    zero = select(ns, 'test', 'C2')
    assert zero['cost_usd.strict_total'] == 0 and zero['cost_usd.coverage'] == 1
    missing = select(ns, 'test', 'C2-mix')
    assert missing['cost_usd.known_subtotal'] == 1 and missing['cost_usd.coverage'] == .5
    assert pd.isna(missing['cost_usd.strict_total'])
    partial = select(ns, 'val', 'C2-mix', 'hint')
    assert partial['cost_usd.coverage'] == 1 and partial['n_records_complete_traces'] == 0
    assert pd.isna(partial['cost_usd.strict_total'])
    warnings = ns['warning_table'].set_index('record_index')
    assert set(warnings.index) == {5,6,7}
    assert warnings.loc[5, 'metrics.cost_usd.status'] == 'not_checkable'
    assert not warnings.loc[6, 'traces_complete']
    assert warnings.loc[6, 'metrics.cost_usd.status'] == 'not_checkable'
    assert warnings.loc[7, 'metrics.cost_usd.status'] == 'mismatch'
    assert warnings.loc[7, 'metrics.cost_usd.delta'] == -5


def test_hash_filters_and_exports(executed):
    ns = executed
    assert ns['SYNTHETIC_ONLY'] and ns['SEED'] == 117
    payload = dict(seed=117, records=ns['fixture'])
    def digest(p):
        return hashlib.sha256(json.dumps(p, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    assert ns['fixture_sha256'] == digest(payload)
    changed = copy.deepcopy(payload)
    changed['records'][0]['traces'][0]['cost_usd'] = 99
    assert digest(changed) != digest(payload)
    assert ns['fixture'] == ns['before']
    assert all(r['review_status'] == 'not_reviewed' for r in ns['fixture'])
    selected = ns['filter_scope'](ns['scope_table'], mode='full')
    assert len(selected) == 2
    selected.loc[:, 'config'] = 'changed'
    assert 'changed' not in set(ns['scope_table'].config)
    for filename in ('cost_latency.png','coverage.png'):
        assert (ns['OUTPUT'] / filename).read_bytes().startswith(b'\x89PNG')
    exported = json.loads((ns['OUTPUT'] / 'scope.json').read_text())
    assert exported[5]['cost_usd.strict_total'] is None
    assert 'NOT wall-clock API' in (ns['OUTPUT'] / 'report.md').read_text()


def test_saved_clean_kernel_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in cells)
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) >= 2
    source = '\n'.join(c.source for c in cells)
    assert 'from eval.chain_step_breakdown import summarize_chain_step_breakdown' in source
    assert 'fillna(0)' not in source and 'load_chain_records' not in source
