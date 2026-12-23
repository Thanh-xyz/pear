"""AP619: regress displayed HTML/figure against a frozen synthetic oracle.

Expected values never use notebook tables, details, or the production helper.
"""
import ast
import copy
from collections import Counter
from html.parser import HTMLParser
import json
import math
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/93_phobert_margin_sensitivity_offline.ipynb'
LEVELS = (0., .00001, .001, .01)
FIXTURES = (
    ('far_local', (4., -4., -4.)),
    ('near_local', (.000001, 1., -1.)),
    ('near_flash', (-1., -.000001, 1.)),
    ('exact_threshold', (0., -1., -1.)),
    ('multiple_eligible', (1., 3., 4.)),
    ('fallback_pro', (-2., -3., -4.)),
)


def _oracle():
    # PCG64 and ordering are part of the frozen AP206 experiment specification.
    rng = np.random.Generator(np.random.PCG64(206))
    magnitudes = rng.uniform(.5, 1., (8, 6, 3))
    directions = [*magnitudes, *(-magnitudes)]
    sigmoid = lambda z: 1. / (1. + math.exp(-float(z)))
    # Independent logit-space eligibility, not the router's probability helper.
    route = lambda z: next((i for i, value in enumerate(z) if value >= 0), 2)
    rows, summaries, transitions = [], [], []
    for level in LEVELS:
        errors, changed, counts = [], 0, Counter()
        for trial, direction in enumerate(directions):
            for i, (name, logits) in enumerate(FIXTURES):
                noise = [level * float(v) for v in direction[i]]
                perturbed = [z + d for z, d in zip(logits, noise)]
                baseline_p = [sigmoid(z) for z in logits]
                perturbed_p = [sigmoid(z) for z in perturbed]
                error = [abs(a - b) for a, b in zip(baseline_p, perturbed_p)]
                base, tier = route(logits), route(perturbed)
                errors.extend(error)
                changed += base != tier
                counts[base, tier] += 1
                rows.append(dict(noise_level=level, trial=trial, fixture_id=name,
                                 threshold=.5, baseline_tier=base, perturbed_tier=tier,
                                 changed=base != tier,
                                 max_abs_logit_delta=max(map(abs, noise)),
                                 max_abs_probability_delta=max(error),
                                 sum_abs_probability_delta=sum(error),
                                 baseline_probabilities=baseline_p,
                                 perturbed_probabilities=perturbed_p))
        assert sum(counts.values()) == 96 and len(errors) == 288
        summaries.append(dict(noise_level=level, threshold=.5, n_fixtures=6,
                              n_trials=16, decision_denominator=96,
                              probability_denominator=288, route_changes=changed,
                              route_change_rate=changed / 96,
                              max_abs_probability_delta=max(errors),
                              mean_abs_probability_delta=math.fsum(errors) / 288))
        transitions.extend(dict(noise_level=level, baseline_tier=a,
                                perturbed_tier=b, count=n)
                           for (a, b), n in sorted(counts.items()))
    return rows, summaries, transitions


class _Rows(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in {'td', 'th'}:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {'td', 'th'} and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _records(html):
    rows = _Rows(html).rows
    assert rows and all(len(row) == len(rows[0]) for row in rows)
    assert '...' not in rows[0], 'A truncated UI table is not verifiable'
    return [dict(zip(rows[0][1:], row[1:])) for row in rows[1:]]


def _check_records(actual, expected):
    assert len(actual) == len(expected)
    for row, want in zip(actual, expected):
        assert set(row) == set(want)
        for key, value in want.items():
            if isinstance(value, bool):
                assert row[key] == str(value)
            elif isinstance(value, int):
                assert int(row[key]) == value
            elif isinstance(value, float):
                # pandas HTML rounds to six decimals/significant digits.
                assert float(row[key]) == pytest.approx(value, abs=5.1e-7, rel=5.1e-6)
            elif isinstance(value, list):
                if row[key].endswith('...'):
                        # pandas reserves one leading alignment space inside the
                        # default 50-character column width. HTML strips it, so
                        # 46 list characters + the ellipsis remain visible.
                        # Check every visible byte; do not invent hidden values.
                        assert len(row[key]) == 49
                        assert row[key] == str(value)[:46] + '...'
                else:
                    np.testing.assert_allclose(ast.literal_eval(row[key]), value,
                                               rtol=5.1e-6, atol=5.1e-7)
            else:
                assert row[key] == value


def test_truncated_list_checks_exact_visible_prefix():
    value = [0.9820137900379085, 0.017986209962091555, 0.017986209962091555]
    visible = '[0.9820137900379085, 0.017986209962091555, 0.0...'
    _check_records([{'probabilities': visible}], [{'probabilities': value}])
    # Neither a changed visible digit nor a different truncation boundary is OK.
    for invalid in (visible.replace('982', '981'),
                    str(value)[:45] + '...', str(value)[:47] + '...'):
        with pytest.raises(AssertionError):
            _check_records([{'probabilities': invalid}], [{'probabilities': value}])


def _check_html(htmls):
    assert len(htmls) == 7
    rows, summaries, transitions = _oracle()
    provenance = _records(htmls[0])
    assert len(provenance) == 1
    assert provenance[0]['measurement_kind'] == 'synthetic_logit_sensitivity'
    assert provenance[0]['model_inference_measured'] == 'False'
    assert provenance[0]['seed'] == '206'
    assert provenance[0]['review_status'] == 'not_reviewed'
    _check_records(_records(htmls[1]), summaries)
    keys = ('noise_level', 'n_fixtures', 'n_trials', 'decision_denominator',
            'probability_denominator')
    _check_records(_records(htmls[2]), [{k: s[k] for k in keys} for s in summaries])
    _check_records(_records(htmls[3]), transitions)
    selected = [r for r in rows if r['noise_level'] == .00001 and r['baseline_tier'] == 0]
    _check_records(_records(htmls[4]), [dict(noise_level=.00001, baseline_tier=0,
                   selected_decisions=len(selected),
                   selected_changes=sum(r['changed'] for r in selected),
                   review_status='not_reviewed')])
    _check_records(_records(htmls[5]), [r for r in transitions
                   if r['noise_level'] == .00001 and r['baseline_tier'] == 0])
    _check_records(_records(htmls[6]), [dict(r, review_status='not_reviewed')
                                      for r in selected[:12]])


def _check_artists(figures):
    _, summary, _ = _oracle()
    assert len(figures) == 1 and len(figures[0]) == 2
    left, right = figures[0]
    for panel in (left, right):
        assert panel['xlabel'] == 'noise_level (maximum absolute logit perturbation)'
        assert panel['xticklabels'] == [f'{x:g}' for x in LEVELS]
        assert panel['xticks'] == [0, 1, 2, 3]
        assert panel['ylim'][0] == 0
    assert left['title'] == 'Decision sensitivity (not accuracy)'
    assert left['ylabel'] == 'Route changes (% of paired decisions)'
    assert left['legend'] == ['Changed decisions / 96 per level']
    assert left['ylim'] == [0, 100]
    assert not left['lines'] and not right['bars']
    np.testing.assert_allclose(left['bars'], [[i, .8, s['route_change_rate'] * 100]
                                             for i, s in enumerate(summary)], atol=1e-14, rtol=0)
    assert right['title'] == 'Probability sensitivity (not decision rate)'
    assert right['ylabel'] == 'Absolute probability difference (0–1 units)'
    assert right['legend'] == ['Maximum absolute probability delta',
                                'Mean absolute delta / 288 probabilities']
    assert len(right['lines']) == 2
    for line, key in zip(right['lines'], ('max_abs_probability_delta',
                                         'mean_abs_probability_delta')):
        np.testing.assert_array_equal(line[0], range(4))
        np.testing.assert_allclose(line[1], [s[key] for s in summary], atol=1e-14, rtol=0)
    assert right['ylim'][1] >= max(s['max_abs_probability_delta'] for s in summary)


GUARD = '''
import builtins, socket, json
def _block(*args, **kwargs):
    raise AssertionError('AP619 forbids network/DNS/model loading')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _block)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _block)
_original_import = builtins.__import__
def _offline(name, *args, _original=_original_import, _blocked=_block, **kwargs):
    if name.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'pyvi', 'huggingface_hub', 'openai', 'anthropic', 'requests', 'httpx', 'urllib3'}:
        _blocked()
    return _original(name, *args, **kwargs)
builtins.__import__ = _offline
from src.routers.phobert import PhoBERTRouter
for _name in ('_load_local_checkpoint', '_load_pytorch_logits_fn', '_load_onnx_logits_fn'):
    setattr(PhoBERTRouter, _name, _block)
import IPython.display as _display_module
from matplotlib.figure import Figure
_display_original = _display_module.display
_figures = []
def _capture(*objects, **kwargs):
    for f in objects:
        if isinstance(f, Figure):
            _figures.append([
                dict(title=a.get_title(), xlabel=a.get_xlabel(), ylabel=a.get_ylabel(),
                     ylim=list(a.get_ylim()), xticks=list(a.get_xticks()),
                     xticklabels=[t.get_text() for t in a.get_xticklabels()],
                     legend=[t.get_text() for t in a.get_legend().get_texts()],
                     bars=[[p.get_x()+p.get_width()/2, p.get_width(), p.get_height()] for p in a.patches],
                     lines=[[list(l.get_xdata()), list(l.get_ydata())] for l in a.lines])
                for a in f.axes])
    return _display_original(*objects, **kwargs)
_display_module.display = _capture
'''


@pytest.fixture(scope='module')
def presentation(tmp_path_factory):
    target = tmp_path_factory.mktemp('ap619')
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(
        "print('AP619_ARTISTS=' + json.dumps(_figures, default=float))"))
    try:
        NotebookClient(nb, timeout=120, kernel_name='python3', resources={
            'metadata': {'path': str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    codes = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    htmls = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    text = ''.join(o.get('text', '') for o in nb.cells[-1].outputs)
    figures = json.loads(text.split('AP619_ARTISTS=', 1)[1])
    nbformat.write(nb, target / 'executed.ipynb')
    (target / 'presentation.json').write_text(json.dumps(dict(html=htmls, figures=figures)))
    return htmls, figures


def test_displayed_html_against_independent_trials(presentation):
    _check_html(presentation[0])


def test_display_time_artists_against_independent_trials(presentation):
    _check_artists(presentation[1])


@pytest.mark.parametrize('table,column', [(3, 'count'), (2, 'decision_denominator'),
                                        (2, 'probability_denominator')])
def test_copied_html_numeric_mutations_rejected(presentation, table, column):
    import re
    htmls = list(presentation[0])
    headers = _Rows(htmls[table]).rows[0]
    # Modify exactly the requested data cell in the first body row, not namespace.
    body = htmls[table].index('<tbody>')
    prefix, tail = htmls[table][:body], htmls[table][body:]
    cells = list(re.finditer(r'<td>(.*?)</td>', tail, re.S))
    cell = cells[headers.index(column) - 1]
    tail = tail[:cell.start(1)] + str(int(cell.group(1)) + 1) + tail[cell.end(1):]
    htmls[table] = prefix + tail
    with pytest.raises(AssertionError):
        _check_html(htmls)
    _check_html(presentation[0])


def test_copied_bar_height_mutation_rejected(presentation):
    figures = copy.deepcopy(presentation[1])
    figures[0][0]['bars'][1][2] += 1
    with pytest.raises(AssertionError):
        _check_artists(figures)
    _check_artists(presentation[1])
