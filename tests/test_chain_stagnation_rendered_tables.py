"""AP683: inspect displayed HTML and Matplotlib artists, not just UI variables.

The diagnostic helper remains the only classification implementation. A small
frozen oracle and mutation controls protect the presentation boundary separately.
No optional HTML parser dependency or live model is needed.
"""
from copy import deepcopy
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/76_chain_stagnation_offline.ipynb'
IDENTITY = ['id', 'split', 'config', 'mode']
TRAJECTORY = IDENTITY + [
    'n_solve_slots', 'n_observed_solve', 'n_unobserved_solve',
    'structurally_comparable', 'sufficient_observation', 'complete_observation',
    'finding_kinds', 'review_status',
]


class TableParser(HTMLParser):
    """Read pandas' rendered header names and data cells (ignore index th)."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.headers, self.rows = [], []
        self.in_head = False
        self.tag = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'thead':
            self.in_head = True
        if tag == 'tr':
            self.row = []
        if tag in ('td', 'th'):
            self.tag, self.parts = tag, []

    def handle_data(self, data):
        if self.tag:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.tag:
            text = ''.join(self.parts).strip()
            if self.in_head and tag == 'th' and text:
                self.headers.append(text)
            elif tag == 'td':
                self.row.append(text)
            self.tag = None
        if tag == 'tr' and self.row:
            self.rows.append(self.row)
        if tag == 'thead':
            self.in_head = False


def table_with_columns(htmls, columns):
    # No reliance on display order or a fixed table number.
    matches = [TableParser(h) for h in htmls]
    matches = [t for t in matches if set(t.headers) == set(columns)]
    assert len(matches) == 1, (columns, [t.headers for t in matches])
    table = matches[0]
    assert all(len(row) == len(table.headers) for row in table.rows)
    return [dict(zip(table.headers, row)) for row in table.rows]


def assert_frame(htmls, frame):
    actual = table_with_columns(htmls, frame.columns)
    # Pandas HTML formats list-valued cells without Python string quotes.
    expected = [{k: ('[' + ', '.join(map(str, v)) + ']'
                     if isinstance(v, list) else str(v)) for k, v in row.items()}
                for row in frame.to_dict(orient='records')]
    assert actual == expected
    return actual


def replay(monkeypatch, *, filters=None, texts=None):
    """Run actual cells offline, intercept objects at the display boundary."""
    import IPython.display
    import matplotlib.pyplot as plt

    def forbidden(*args, **kwargs):
        raise AssertionError('network forbidden in offline presentation replay')

    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.chdir(ROOT)
    htmls, selected_htmls, figures = [], [], []
    stage = {'selected': False}

    def capture(obj):
        if isinstance(obj, pd.DataFrame):
            target = selected_htmls if stage['selected'] else htmls
            target.append(obj._repr_html_())
        elif isinstance(obj, plt.Figure):
            figures.append(obj)

    monkeypatch.setattr(IPython.display, 'display', capture)
    ns = {'get_ipython': lambda: None}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] != 'code':
            continue
        source = ''.join(cell['source'])
        stage['selected'] = 'Selected records:' in source
        if stage['selected'] and filters is not None:
            source = source.replace(
                'FILTERS = dict(split=None, config=None, mode=None, finding_kind=None)',
                f'FILTERS = {filters!r}')
        if texts is not None:
            source = source.replace(
                "whitespace['traces'][3]['text'] = ' A'",
                f"whitespace['traces'][1]['text'] = {texts[0]!r}\n"
                f"whitespace['traces'][3]['text'] = {texts[1]!r}")
        exec(compile(source, str(NOTEBOOK), 'exec'), ns)
    return ns, htmls, selected_htmls, figures


@pytest.fixture(scope='module')
def rendered():
    with pytest.MonkeyPatch.context() as monkeypatch:
        yield replay(monkeypatch)


@pytest.fixture(scope='module')
def clean_kernel():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    # nbclient starts a new kernel; no in-process namespace can mask a failure.
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def expected_frames(ns):
    ledger = ns['cached']
    rows = deepcopy(ledger['trajectories'])
    for row in rows:
        row['finding_kinds'] = sorted({f['kind'] for f in row['findings']})
        row['review_status'] = 'not_reviewed'
    observations = [dict(**{k: r[k] for k in IDENTITY}, **o)
                    for r in rows for o in r['observations']]
    findings = [dict(**{k: r[k] for k in IDENTITY}, **f)
                for r in rows for f in r['findings']]
    summary = dict(n_records=7, n_findings=2, n_records_with_findings=2,
                   n_observed_solve=13, n_solve_slots=16,
                   n_sufficient_observation=4, n_complete_observation=4)
    return [pd.DataFrame([summary]), pd.DataFrame(ledger['rows']),
            pd.DataFrame(rows)[TRAJECTORY], pd.DataFrame(observations),
            pd.DataFrame(findings)]


def test_clean_kernel_six_html_tables_match_ledger(clean_kernel, rendered):
    htmls, selected = [], []
    outputs = []
    for cell in clean_kernel.cells:
        if cell.cell_type != 'code':
            continue
        assert cell.execution_count is not None
        outputs.extend(cell.outputs)
        target = selected if 'Selected records:' in cell.source else htmls
        target.extend(o['data']['text/html'] for o in cell.outputs
                      if 'text/html' in o.get('data', {}))
    assert not any(o.output_type == 'error' for o in outputs)
    pngs = [o['data']['image/png'] for o in outputs
            if 'image/png' in o.get('data', {})]
    import base64
    assert pngs and all(base64.b64decode(p).startswith(b'\x89PNG\r\n\x1a\n')
                        for p in pngs)
    assert len(htmls) == 5 and len(selected) == 1
    for frame in expected_frames(rendered[0]):
        assert_frame(htmls, frame)
    assert_frame(selected, expected_frames(rendered[0])[2])


def test_rendered_linkage_attempts_fingerprints_and_missingness(rendered):
    ns, htmls, _, _ = rendered
    frames = expected_frames(ns)
    observations = assert_frame(htmls, frames[3])
    findings = assert_frame(htmls, frames[4])
    trajectories = {r['id']: r for r in assert_frame(htmls, frames[2])}
    assert len(observations) == 13 and len(findings) == 2
    assert {r['id'] for r in findings} == {'repeat', 'return'}
    assert {r['kind'] for r in findings} == {'consecutive_repeat', 'return_to_earlier'}
    lookup = {(r['id'], r['attempt'], r['position']): r for r in observations}
    records = {r['id']: r for r in ns['records']}
    for row in observations:
        trace = records[row['id']]['traces'][int(row['position'])]
        assert row['attempt'] == str(trace['attempt'])
        assert row['text_sha256'] == hashlib.sha256(trace['text'].encode('utf-8')).hexdigest()
    for finding in findings:
        for prefix in ('', 'previous_'):
            linked = lookup[(finding['id'], finding[prefix + 'attempt'],
                             finding[prefix + 'position'])]
            assert linked['text_sha256'] == finding['text_sha256']
            assert all(linked[k] == finding[k] for k in IDENTITY)
    for identity, observed in [('whitespace', '2'), ('failed', '1'),
                               ('malformed', '2'), ('unobserved', '0')]:
        row = trajectories[identity]
        assert row['n_observed_solve'] == observed
        assert row['finding_kinds'] == '[]'
        assert row['review_status'] == 'not_reviewed'
    assert trajectories['malformed']['structurally_comparable'] == 'False'
    for identity in ('failed', 'malformed', 'unobserved'):
        assert trajectories[identity]['sufficient_observation'] == 'False'
        assert trajectories[identity]['complete_observation'] == 'False'
    assert not any('correct' in c.lower() for f in frames for c in f.columns)


def assert_figure(fig, ns):
    left, right = fig.axes
    ledger = ns['cached']['trajectories']
    assert [p.get_height() for p in left.patches] == [1, 1]
    coverage = [sum(not r[key] for r in ledger) for key in
                ('sufficient_observation', 'complete_observation', 'structurally_comparable')]
    assert coverage == [3, 3, 1]  # flags overlap; these are not disjoint classes
    assert [p.get_height() for p in right.patches] == coverage
    assert left.get_title() == 'Exact UTF-8 repeats: 2 findings / 7 records'
    assert right.get_title() == 'Observation gaps: denominator = 7 records'
    assert left.get_ylabel() == 'Findings (occurrences)'
    assert right.get_ylabel() == 'Records (count)'
    assert [t.get_text() for t in left.get_xticklabels()] == ['Consecutive\nrepeat', 'Return to\nearlier']
    assert [t.get_text() for t in right.get_xticklabels()] == [
        'Insufficient\nobservation', 'Incomplete\nobservation', 'Structurally\nincomparable']
    for ax in fig.axes:
        assert ax.get_ylim()[0] == 0 and ax.get_xlabel()
        assert [t.get_text() for t in ax.texts] == [str(int(p.get_height())) for p in ax.patches]
    assert [t.get_text() for t in left.get_legend().texts] == ['Repeated occurrences']
    assert [t.get_text() for t in right.get_legend().texts] == ['Records; flags may overlap']


def test_actual_figure_artists_match_occurrence_and_coverage_ledger(rendered):
    assert len(rendered[3]) == 1
    assert_figure(rendered[3][0], rendered[0])


@pytest.mark.parametrize('filters,ids', [
    ({'finding_kind': 'return_to_earlier'}, {'return'}),
    ({'split': 'test'}, {'whitespace', 'malformed'}),
    ({'config': 'C2-mix', 'mode': 'full'}, {'failed'}),
    ({'mode': ''}, set()),
    ({'split': 'absent'}, set()),
])
def test_displayed_filtered_ids_not_just_cached_variables(monkeypatch, filters, ids):
    ns, _, htmls, figures = replay(monkeypatch, filters=filters)
    rows = table_with_columns(htmls, TRAJECTORY)
    assert {r['id'] for r in rows} == ids
    assert all(r['review_status'] == 'not_reviewed' for r in rows)
    assert len(rows) == len(ids)
    assert_figure(figures[0], ns)  # whole-fixture figure must not follow selection


@pytest.mark.parametrize('texts', [('A', ' A'), ('é', 'e\u0301'), ('A', 'A\u00a0')])
def test_rendered_exact_utf8_no_whitespace_or_unicode_normalization(monkeypatch, texts):
    ns, htmls, _, _ = replay(monkeypatch, texts=texts)
    frames = expected_frames(ns)
    rows = [r for r in assert_frame(htmls, frames[3]) if r['id'] == 'whitespace']
    assert [r['text_sha256'] for r in rows] == [
        hashlib.sha256(t.encode('utf-8')).hexdigest() for t in texts]
    assert len({r['text_sha256'] for r in rows}) == 2
    assert not any(r['id'] == 'whitespace' for r in assert_frame(htmls, frames[4]))


def test_mutation_finding_kind_is_detected(rendered):
    ns, htmls, _, _ = rendered
    frame = expected_frames(ns)[4]
    damaged = [h.replace('consecutive_repeat', 'return_to_earlier') for h in htmls]
    with pytest.raises(AssertionError):
        assert_frame(damaged, frame)


def test_mutation_coverage_denominator_is_detected(rendered):
    fig = deepcopy(rendered[3][0])
    fig.axes[1].set_title('Observation gaps: denominator = 16 records')
    with pytest.raises(AssertionError):
        assert_figure(fig, rendered[0])


def test_mutation_displayed_filter_id_is_detected(rendered):
    damaged = [h.replace('<td>return</td>', '<td>wrong-id</td>') for h in rendered[2]]
    with pytest.raises(AssertionError):
        assert_frame(damaged, expected_frames(rendered[0])[2])
