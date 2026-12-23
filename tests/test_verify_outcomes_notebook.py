"""AP125: synthetic offline helper parity, hand denominators, immutable filters."""
import builtins
import copy
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest

from eval.verify_diagnostics import summarize_verify_diagnostics
from eval.chain_retry_trajectories import summarize_chain_retry_trajectories

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/60_verify_outcomes_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    ns = {'__name__': '__main__', 'ARTIFACT_ROOT': tmp_path_factory.mktemp('ap125')}
    real_import = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name in {'src.chains.chain', 'scripts.run_chains'} or name.split('.')[0] in {'requests', 'httpx', 'openai', 'transformers', 'torch'}:
            raise AssertionError(f'Forbidden backend: {name}')
        return real_import(name, *args, **kwargs)

    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden')

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(builtins, '__import__', guarded)
        for target, attr in [(socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'create_connection'), (socket, 'getaddrinfo')]:
            patch.setattr(target, attr, denied)
        for cell in nbformat.read(NOTEBOOK, 4).cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_helper_parity_and_scopes(executed):
    ns = executed
    assert ns['verify_report'] == summarize_verify_diagnostics(ns['records'])
    assert ns['retry_report'] == summarize_chain_retry_trajectories(ns['records'])
    assert len(ns['records']) == 40
    assert len(ns['coverage']) == 4
    assert ns['outcomes'].review_status.eq('not_reviewed').all()
    assert ns['outcomes'].retry_budget_exhausted.isna().all()
    assert ns['fixture_hash'] == ns['digest'](ns['records'])
    for row in ns['verify_report']['rows']:
        assert [row[k] for k in ['n_total', 'n_comparable', 'n_error', 'n_no_verify', 'n_unknown']] == [10, 7, 1, 1, 1]
        assert row['table_2x2'] == dict(accepted_correct=2, accepted_wrong=3, rejected_correct=1, rejected_wrong=1)
        assert row['accepted_but_wrong'] == dict(count=3, denominator=5, rate=0.6)
        assert row['rejected_but_correct'] == dict(count=1, denominator=2, rate=0.5)
    for _, group in ns['terminal_correctness'].groupby(ns['keys'], dropna=False):
        assert group.n_records.sum() == 10
        retry = group.loc[group.terminal.eq('reject_then_pass')].iloc[0]
        assert (retry.correct_numerator, retry.graded_denominator, retry.correct_rate) == (1, 2, .5)
        error = group.loc[group.terminal.eq('step_error')].iloc[0]
        assert error.graded_denominator == 0 and pd.isna(error.correct_rate)
        assert error.unknown_or_error_numerator == 1


def test_filters_do_not_mutate_source(executed):
    ns = executed
    original = copy.deepcopy(ns['outcomes'].to_dict('records'))
    fixture = copy.deepcopy(ns['records'])
    select = ns['filter_outcomes']
    for mode in ['hint', 'full']:
        rows = select(split='val', config='C3', mode=mode, terminal='reject_then_pass')
        assert len(rows) == 2 and all(r['mode'] == mode for r in rows)
        rows[0]['verdict_sequence'].append('MUTATED')
        rows[0]['correct'] = 'MUTATED'
    assert len(select(split='holdout')) == 10
    assert len(select(correctness_scope='final_tutor_output')) == 20
    assert select(terminal='not-a-terminal') == []
    assert select(split='val', config='C2', terminal='missing_trace')[0]['logged_verdict'] == 'pass'
    assert ns['outcomes'].to_dict('records') == original
    assert ns['records'] == fixture


def test_artifacts_and_chart(executed):
    ns = executed
    out = ns['OUT']
    manifest = json.loads((out / 'artifact_manifest.json').read_text())
    assert set(manifest) == {'fixture.json', 'helper_reports.json', 'metadata.json', 'coverage.csv', 'terminal_correctness.csv', 'outcomes.csv', 'verdict_terminal.png', 'report.md'}
    for name, digest in manifest.items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    assert json.loads((out / 'fixture.json').read_text()) == ns['records']
    assert json.loads((out / 'helper_reports.json').read_text()) == {'verify': ns['verify_report'], 'retry': ns['retry_report']}
    for name in ['coverage', 'terminal_correctness', 'outcomes']:
        assert len(pd.read_csv(out / f'{name}.csv')) == len(ns[name])
    assert (out / 'verdict_terminal.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    for ax in ns['axes']:
        assert ax.get_ylim()[0] == 0
        assert 'records' in ax.get_ylabel() and 'split / config / mode' in ax.get_xlabel()
        assert ax.get_legend() is not None
        assert sum(p.get_height() for p in ax.patches) == 40


def test_saved_clean_run():
    nb = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(nb)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    evidence = [o.data['application/json'] for o in outputs if 'application/json' in o.get('data', {})]
    assert len(evidence) == 1
    assert evidence[0]['metadata']['n_records'] == 40
    assert evidence[0]['terminal_counts'] == dict(missing_trace=4, inconsistent_trace=0, step_error=4, record_error=0, no_verify=0, unknown_verdict=4, pass_first=12, reject_then_pass=8, rejected_at_end=8)
    for p, digest in evidence[0]['metadata']['helpers'].items():
        assert hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == digest
