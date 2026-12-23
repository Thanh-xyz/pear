"""AP644: display-layer regression against raw positive/negative pair credits."""
import copy
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/source_stratified_auc_offline.ipynb"
SCENARIOS = ("baseline", "single_class_source", "source_shifted")


def raw_rows(scenario):
    rows = [dict(id=f"{s}-{i:02}", source=s, target=int(i < n),
                 score=score - (1 if scenario == "source_shifted" and s == "high" else 0))
            for s, n, score in (("high", 9, .9), ("low", 1, .1)) for i in range(10)]
    if scenario == "single_class_source":
        rows.append(dict(id="only-positive", source="single", target=1, score=.5))
    return rows


def oracle(scenario):
    """Enumerate observations, never call the estimator or use its DataFrames."""
    rows = raw_rows(scenario)
    sources = sorted({r["source"] for r in rows})
    pairs = [(p, n) for p in rows if p["target"] == 1
             for n in rows if n["target"] == 0]
    def counts(selected):
        wins = sum(p["score"] > n["score"] for p, n in selected)
        ties = sum(p["score"] == n["score"] for p, n in selected)
        size = len(selected)
        credit = wins + ties / 2
        return dict(concordant=wins, ties=ties, discordant=size-wins-ties,
                    pairs=size, credit=credit, auc=credit/size if size else None,
                    weight=size/len(pairs), auc_contribution=credit/len(pairs),
                    scenario=scenario, total_pairs=len(pairs))
    blocks = [dict(positive_source=p, negative_source=n,
                   kind="within" if p == n else "between",
                   **counts([(a, b) for a, b in pairs
                             if a["source"] == p and b["source"] == n]))
              for p in sources for n in sources]
    components = [dict(kind=k, **counts([(p, n) for p, n in pairs
                  if (p["source"] == n["source"]) == (k == "within")]))
                  for k in ("within", "between")]
    per_source = []
    for s in sources:
        subset = [r for r in rows if r["source"] == s]
        auc = next(b["auc"] for b in blocks
                   if b["positive_source"] == b["negative_source"] == s)
        positives = sum(r["target"] for r in subset)
        per_source.append(dict(source=s, rows=len(subset), positives=positives,
                               negatives=len(subset)-positives, auc=auc,
                               reason="single_class_source" if auc is None else None,
                               scenario=scenario))
    eligible = [s for s in per_source if s["auc"] is not None]
    pooled = counts(pairs)["auc"]
    summary = dict(scenario=scenario, pooled_auc=pooled, reconstructed_auc=pooled,
                   macro_source_auc=sum(s["auc"] for s in eligible)/len(eligible),
                   total_pairs=len(pairs), eligible_sources=len(eligible),
                   total_sources=len(sources), source_coverage=len(eligible)/len(sources),
                   eligible_rows=sum(s["rows"] for s in eligible), total_rows=len(rows))
    return summary, per_source, blocks, components


class Table(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.attrs, self.selects = [], [], []
        self.row = self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
            self.attrs.append(dict(attrs))
        elif tag in {"th", "td"}:
            self.cell = []
        elif tag == "select":
            self.selects.append(dict(attrs))

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {"th", "td"} and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def records(self, indexed=True):
        rows = [r[1:] if indexed else r for r in self.rows]
        assert rows and all(len(r) == len(rows[0]) for r in rows)
        return [dict(zip(rows[0], r)) for r in rows[1:]]


def check_records(actual, expected):
    assert len(actual) == len(expected)
    for a, e in zip(actual, expected):
        assert set(a) == set(e)
        for key, value in e.items():
            if value is None:
                assert a[key] in {"NaN", "nan", "None"}
            elif isinstance(value, (float, int)):
                assert float(a[key]) == pytest.approx(value, abs=5.1e-7)
            else:
                assert a[key] == value


def check_html(htmls):
    assert len(htmls) == 7
    expected = [oracle(s) for s in SCENARIOS]
    for index, group in ((1, 0), (2, 1), (3, 2), (4, 3)):
        rows = [e[group] for e in expected] if group == 0 else [r for e in expected for r in e[group]]
        check_records(Table(htmls[index]).records(), rows)
    interactive = Table(htmls[5])
    all_blocks = [r for e in expected for r in e[2]]
    check_records(interactive.records(indexed=False), all_blocks)
    assert [s["name"] for s in interactive.selects] == ["scenario", "kind"]
    for select in interactive.selects:
        assert "r.hidden=" in select["onchange"]
        assert "getAttribute('data-'" in select["onchange"]
    for attrs, row in zip(interactive.attrs[1:], all_blocks):
        assert attrs == {"data-scenario": row["scenario"], "data-kind": row["kind"]}
    check_records(Table(htmls[6]).records(), [r for r in expected[0][2] if r["kind"] == "between"])


def check_bars(figures):
    assert len(figures) == 1
    f = figures[0]
    assert f["legend"] == ["within", "between"]
    assert f["ticks"] == list(SCENARIOS)
    assert f["ylim"] == [0, 1]
    assert "total pairs" in f["ylabel"] and "denominator" in f["xlabel"]
    assert len(f["bars"]) == 2
    for j, kind in enumerate(("within", "between")):
        assert len(f["bars"][j]) == 3
        for i, scenario in enumerate(SCENARIOS):
            parts = oracle(scenario)[3]
            height = parts[j]["credit"] / parts[j]["total_pairs"]
            bottom = 0 if kind == "within" else parts[0]["auc_contribution"]
            assert f["bars"][j][i] == pytest.approx([i, .5, bottom, height])
    assert f["texts"] == [f"{oracle(s)[0]['pooled_auc']:.3f}; {oracle(s)[0]['total_pairs']} pairs" for s in SCENARIOS]


GUARD = '''
import socket, json
def _deny(*a, **k):
    raise AssertionError('AP644 forbids network')
for _n in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _n): setattr(socket.socket, _n, _deny)
for _n in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _n, _deny)
from examples import source_stratified_auc_offline as _h
_original_analyze = _h.analyze_auc
_calls = []
def _spy(frame):
    _calls.append(frame.to_dict('records'))
    return _original_analyze(frame)
_h.analyze_auc = _spy
import matplotlib.pyplot as _plt
_figures = []
_show = _plt.show
def _capture(*a, **k):
    for number in _plt.get_fignums():
        for ax in _plt.figure(number).axes:
            _figures.append(dict(legend=[t.get_text() for t in ax.get_legend().get_texts()],
                ticks=[t.get_text() for t in ax.get_xticklabels()], ylim=list(ax.get_ylim()),
                xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(), texts=[t.get_text() for t in ax.texts],
                bars=[[[p.get_x()+p.get_width()/2, p.get_width(), p.get_y(), p.get_height()]
                       for p in c] for c in ax.containers]))
    return _show(*a, **k)
_plt.show = _capture
'''

CHECK = '''
_before = blocks.copy(deep=True)
_count = len(_calls)
from itertools import product
for _scenario, _kind, _pos, _neg in product(
        [None, *results, 'absent'], [None, 'within', 'between', 'absent'],
        [None, 'high', 'low', 'single', 'absent'], [None, 'high', 'low', 'single', 'absent']):
    _expected = _before.copy(deep=True)
    for _col, _val in dict(scenario=_scenario, kind=_kind, positive_source=_pos, negative_source=_neg).items():
        if _val is not None: _expected = _expected.loc[_expected[_col].eq(_val)]
    _view = filter_blocks(_scenario, _kind, _pos, _neg)
    pd.testing.assert_frame_equal(_view, _expected)
    if len(_view): _view.loc[_view.index[0], 'credit'] = -999
assert len(_calls) == _count == 5
pd.testing.assert_frame_equal(blocks, _before)
print('AP644_CAPTURE=' + json.dumps(dict(figures=_figures, raw=_calls[:3])))
'''


@pytest.fixture(scope="module")
def presentation():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for c in nb.cells:
        if c.cell_type == "code":
            c.outputs, c.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(CHECK))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3", resources={
            "metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    outputs = [o for c in nb.cells if c.cell_type == "code" for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    htmls = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    text = "".join(o.get("text", "") for o in nb.cells[-1].outputs)
    captured = json.loads(text.split("AP644_CAPTURE=", 1)[1])
    assert captured["raw"] == [raw_rows(s) for s in SCENARIOS]
    target = ROOT / "data/processed/autopilot/20261222-sol2/artifacts/AP644"
    target.mkdir(parents=True, exist_ok=True)
    (target / "presentation.json").write_text(json.dumps(dict(
        source_sha256=hashlib.sha256(original).hexdigest(), html=htmls, **captured), indent=2))
    return htmls, captured["figures"]


def test_html_pair_credit_and_single_class_coverage(presentation):
    check_html(presentation[0])
    summary, _, _, components = oracle("baseline")
    assert summary["total_pairs"] == 100 and summary["pooled_auc"] == .9
    assert summary["macro_source_auc"] == .5
    assert [c["credit"] for c in components] == [9, 81]


def test_stacked_bars_use_full_pair_denominator(presentation):
    check_bars(presentation[1])


@pytest.mark.parametrize("mutation", ["unweighted", "undefined_zero", "coverage_zero"])
def test_html_negative_controls(presentation, mutation):
    htmls = list(presentation[0])
    if mutation == "unweighted":
        # Baseline block mean (.5+1+0+.5)/4 = .5, not pooled .9.
        assert "0.9" in htmls[1]
        htmls[1] = htmls[1].replace("0.9", "0.5", 1)
    elif mutation == "undefined_zero":
        assert "NaN" in htmls[2]
        htmls[2] = htmls[2].replace("NaN", "0.0", 1)
    else:
        assert "0.666667" in htmls[1]
        htmls[1] = htmls[1].replace("0.666667", "0.000000", 1)
    with pytest.raises(AssertionError):
        check_html(htmls)
    check_html(presentation[0])


def test_swapped_within_between_bars_rejected(presentation):
    figures = copy.deepcopy(presentation[1])
    figures[0]["bars"].reverse()
    with pytest.raises(AssertionError):
        check_bars(figures)
    check_bars(presentation[1])
