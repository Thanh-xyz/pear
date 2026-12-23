"""AP470 exact probabilities and first-acceptance production trace regression."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks import verify_repeated_acceptance_view as view


@pytest.fixture(scope="module")
def cached():
    return view.build_view()


@pytest.mark.parametrize("arm,tapes", view.TAPES)
def test_exhaustive_weight_and_equal_marginals(arm, tapes):
    assert sum(w for _,w in tapes) == 1
    assert len(tapes) == (8 if arm == "independent" else 2)
    for j in range(3):
        assert sum(w for b,w in tapes if b[j]) == view.P


def test_probabilities_and_denominators(cached):
    for row in cached["summary"].itertuples():
        expected = 1-(1-view.P)**row.max_verify_checks if row.arm == "independent" else view.P
        assert Fraction(row.acceptance_exact) == expected
        assert row.false_acceptance == row.acceptance == float(expected)
        assert row.correctness == 0
        assert row.max_verify_retries == row.max_verify_checks-1
        assert row.chain_weight == 1
        expected_checks = sum((1-view.P)**j for j in range(row.max_verify_checks)) if row.arm == "independent" else view.P+(1-view.P)*row.max_verify_checks
        assert row.expected_checks_per_chain == float(expected_checks)
        assert row.fp_per_realized_check == pytest.approx(float(expected/expected_checks))
        hist = cached["histogram"].query("arm == @row.arm and max_verify_checks == @row.max_verify_checks")
        assert hist.chain_probability.sum() == 1


def test_every_trace_stops_at_first_acceptance(cached):
    assert len(cached["runs"]) == 30
    for run in cached["runs"]:
        bits = tuple(b == "1" for b in run["tape_id"])
        prefix = bits[:run["max_verify_checks"]]
        stop = prefix.index(True)+1 if any(prefix) else len(prefix)
        traces = run["result"]["traces"]
        assert run["n_checks"] == stop
        assert run["n_calls"] == 1+2*stop == run["result"]["total_calls"]
        assert [t["step"] for t in traces] == ["analyze"]+[s for _ in range(stop) for s in ("solve", "verify")]
        assert [t["attempt"] for t in traces[1:]] == [j for j in range(1,stop+1) for _ in range(2)]
        assert [t["parsed_json"]["hop_le"] for t in traces if t["step"] == "verify"] == list(prefix[:stop])
        assert [t["text"] for t in traces if t["step"] == "solve"] == list(view.SOLVES[:stop])
        assert run["accepted"] == any(prefix)
        assert not run["correct"]
        assert run["result"]["cost_usd"] is None


def test_offline_guards_and_filter(monkeypatch, cached):
    monkeypatch.setattr(socket.socket, "connect", view.forbidden)
    monkeypatch.setattr("src.chains.chain._default_client_factory", view.forbidden)
    assert len(view.build_view()["runs"]) == 30
    assert len(view.filter_runs(cached, "independent", 3, "010")) == 1
    assert set(cached["rows"].review_status) == {"not_reviewed"}


def test_notebook_contract():
    path = Path(__file__).resolve().parents[1]/"notebooks/verify_repeated_acceptance_offline.ipynb"
    nb = nbformat.read(path, as_version=4)
    nbformat.validate(nb)
    source = "\n".join(c.source for c in nb.cells)
    assert "verify_repeated_acceptance_view" in source
    assert "not_reviewed" in source
    assert "1−(1−p)^m" in source


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/verify_repeated_acceptance_offline.ipynb"
MIME = "application/x-ap595+json"


def _execute_notebook(tmp_path, mutation=None):
    """Execute a disposable copy; never let AP470 exports touch the repository."""
    before = sha256(NOTEBOOK.read_bytes()).hexdigest()
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    export = "artifact = ROOT/'data/processed/autopilot/20261222-sol2/artifacts/AP470'"
    assert sum(export in c.source for c in nb.cells) == 1
    nb.cells[-1].source = nb.cells[-1].source.replace(export, f"artifact = Path({str(tmp_path / 'exports')!r})")
    if mutation == "acceptance":
        nb.cells[1].source = nb.cells[1].source.replace(
            "display(cached['summary'].T)",
            "display(cached['summary'].assign(acceptance=0).T)")
    elif mutation == "histogram":
        nb.cells[2].source = nb.cells[2].source.replace(
            "display(cached['histogram'])",
            "display(cached['histogram'].assign(chain_probability=0))")
    # Install guards inside the new kernel, not just in the pytest process.
    setup = f'''
import sys, socket, json, io
from pathlib import Path
# Select notebook rendering explicitly before any pyplot import; headless
# kernels may otherwise inherit a non-inline backend and emit no PNG MIME.
get_ipython().run_line_magic('matplotlib', 'inline')
sys.path.insert(0, {str(ROOT)!r})
import src.chains.chain as chain
def denied(*args, **kwargs):
    raise AssertionError('AP595 offline guard')
for name in ('connect', 'connect_ex'):
    setattr(socket.socket, name, denied)
socket.create_connection = socket.getaddrinfo = denied
chain._default_client_factory = denied
repo = Path({str(ROOT)!r}).resolve()
allowed = Path({str(tmp_path)!r}).resolve()
def audit(event, args):
    if event == 'open':
        path, mode, flags = args
        writing = (isinstance(mode, str) and any(x in mode for x in 'wax+')) or (isinstance(flags, int) and flags & 3)
    elif event == 'os.mkdir':
        path, writing = args[0], True
    else:
        return
    if writing and isinstance(path, (str, bytes)):
        p = Path(path).resolve()
        if p.is_relative_to(repo) and not p.is_relative_to(allowed):
            raise AssertionError('AP595 repository write blocked: ' + str(p))
sys.addaudithook(audit)
for probe in (lambda: socket.create_connection(('example.invalid', 443)),
              lambda: chain._default_client_factory('pro'),
              lambda: (repo/'data/processed/autopilot/20261222-sol2/artifacts/AP470/blocked').write_text('blocked')):
    try:
        probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('guard did not block')
import IPython.display as ipd
import pandas as pd
original_display = ipd.display
def capture_display(obj, *args, **kwargs):
    if isinstance(obj, pd.DataFrame):
        payload = dict(kind='frame', value=obj.to_json(orient='split'))
    else:
        payload = dict(kind='object', value=obj)
    original_display({{{MIME!r}: payload}}, raw=True)
    return original_display(obj, *args, **kwargs)
ipd.display = capture_display
'''
    nb.cells.insert(0, nbformat.v4.new_code_cell(setup))
    nb.cells.append(nbformat.v4.new_code_cell(f'''
original_display({{{MIME!r}: dict(kind='plot', value=[dict(
    xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(), ylim=list(ax.get_ylim()),
    legend=[t.get_text() for t in ax.get_legend().get_texts()],
    lines=[dict(x=list(line.get_xdata()), y=list(line.get_ydata())) for line in ax.lines],
    bars=[bar.get_height() for bar in ax.patches]) for ax in axes])}}, raw=True)
'''))
    executed = NotebookClient(nb, timeout=120, kernel_name="python3",
                              resources={"metadata": {"path": str(ROOT)}}).execute()
    assert sha256(NOTEBOOK.read_bytes()).hexdigest() == before
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    assert not [o for o in outputs if o.output_type == 'error']
    assert all(c.execution_count is not None for c in executed.cells if c.cell_type == 'code')
    assert any('30 exact weighted synthetic runs' in o.get('text', '') for o in outputs)
    assert sum('text/html' in o.get('data', {}) for o in outputs) == 5
    assert any('image/png' in o.get('data', {}) for o in outputs)
    captures = [o.data[MIME] for o in outputs if MIME in o.get('data', {})]
    nbformat.write(executed, tmp_path / 'executed.ipynb')
    assert {p.name for p in (tmp_path/'exports').iterdir()} == {
        'tapes.json', 'summary.json', 'rows.json', 'histogram.json', 'traces.json',
        'manifest.json', 'synthetic_acceptance.png'}
    return captures


def _assert_displays(captures):
    """Independent exact tape oracle: no build_view/summary calls here."""
    import io
    import pandas as pd
    frames = [pd.read_json(io.StringIO(c['value']), orient='split',
                           dtype=False) for c in captures if c['kind'] == 'frame']
    tapes, transposed, rows, histogram, selected = frames
    summary = transposed.T
    assert len(tapes) == 10 and len(rows) == 30 and len(summary) == 6
    assert set(rows.review_status) == {'not_reviewed'}
    for arm, ts in tapes.groupby('arm'):
        weights = {r.tape_id: Fraction(r.weight_exact) for r in ts.itertuples()}
        assert len(weights) == (8 if arm == 'independent' else 2)
        assert sum(weights.values()) == 1
        for tape, weight in weights.items():
            assert len(tape) == 3 and set(tape) <= {'0', '1'}
            assert weight == (Fraction(1, 4)**tape.count('1') * Fraction(3, 4)**tape.count('0')
                              if arm == 'independent' else Fraction(1, 4) if tape == '111' else Fraction(3, 4))
        assert all(sum(w for t, w in weights.items() if t[j] == '1') == Fraction(1, 4) for j in range(3))
        for m in (1, 2, 3):
            group = rows[(rows.arm == arm) & (rows.max_verify_checks == m)]
            assert set(group.tape_id) == set(weights) and len(group) == len(weights)
            mass, checks, hist = Fraction(0), Fraction(0), {j: Fraction(0) for j in range(1, m+1)}
            for r in group.itertuples():
                prefix = r.tape_id[:m]
                stop = prefix.index('1')+1 if '1' in prefix else m
                w = weights[r.tape_id]
                assert Fraction(r.weight_exact) == w
                assert r.n_checks == stop and r.n_calls == 1+2*stop
                assert bool(r.accepted) == bool(r.false_acceptance) == ('1' in prefix)
                assert not r.correct
                mass += w * ('1' in prefix)
                checks += w * stop
                hist[stop] += w
            s = summary[(summary.arm == arm) & (summary.max_verify_checks == m)].iloc[0]
            assert Fraction(s.acceptance_exact) == mass
            assert s.acceptance == s.false_acceptance == float(mass)
            assert s.correctness == 0 and s.chain_weight == 1
            assert s.max_verify_retries == m-1
            assert s.expected_checks_per_chain == pytest.approx(float(checks))
            assert s.expected_calls_per_chain == pytest.approx(float(1+2*checks))
            assert s.marginal_fp_per_potential_check == .25
            assert s.fp_per_realized_check == pytest.approx(float(mass/checks))
            h = histogram[(histogram.arm == arm) & (histogram.max_verify_checks == m)]
            assert len(h) == m and set(h.n_checks) == set(hist)
            for r in h.itertuples():
                assert r.chain_probability == float(hist[r.n_checks])
    assert len(selected) == 1
    r = selected.iloc[0]
    assert (r.arm, r.tape_id, r.max_verify_checks, r.n_checks, r.n_calls) == ('independent', '010', 3, 2, 5)
    assert r.accepted and not r.correct
    objects = [c['value'] for c in captures if c['kind'] == 'object']
    manifest, trace = objects
    assert manifest['cost_usd'] is None and manifest['latency_s'] is None
    assert manifest['review_status'] == 'not_reviewed'
    assert [t['step'] for t in trace] == ['analyze', 'solve', 'verify', 'solve', 'verify']
    assert [t['parsed_json']['hop_le'] for t in trace if t['step'] == 'verify'] == [False, True]
    assert [t['text'] for t in trace if t['step'] == 'solve'] == ['3', '4']
    assert all(t.get('cost_usd') is None for t in trace)
    plot, = [c['value'] for c in captures if c['kind'] == 'plot']
    for ax in plot:
        assert ax['xlabel'] and ax['ylabel'] and len(ax['legend']) >= 2
        assert ax['ylim'] == [0, 1]
    assert plot[0]['lines'][0]['y'] == [.25, .25, .25]
    assert plot[0]['lines'][1]['y'] == [.25, .4375, .578125]
    assert plot[1]['bars'] == [.25, 0, .75, .25, .1875, .5625]


def test_notebook_fresh_kernel_displays(tmp_path):
    _assert_displays(_execute_notebook(tmp_path))
    runs = json.loads((tmp_path/'exports/traces.json').read_text())
    assert len(runs) == 30
    assert all(r['result']['cost_usd'] is None for r in runs)


@pytest.mark.parametrize('mutation', ['acceptance', 'histogram'])
def test_notebook_display_negative_control(tmp_path, mutation):
    captures = _execute_notebook(tmp_path, mutation)
    with pytest.raises(AssertionError):
        _assert_displays(captures)
