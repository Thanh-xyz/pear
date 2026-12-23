"""AP640: clean-kernel presentation contract, independently paired from locked ratings.

Only in-memory instrumentation is injected; notebook/helper bytes are never written.
The +1 effect is deliberately synthetic, not evidence about a real model.
"""
from copy import deepcopy
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/tutor_judge_author_label_bias_offline.ipynb'
HELPER = ROOT / 'notebooks/tutor_judge_author_label_bias_view.py'
CRITERIA = ['clarity', 'correctness', 'natural_vi', 'pedagogy']
IDS = {f'{i:03d}-{mode}' for i in range(1, 5) for mode in ('hint', 'full')}


class _Rows(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _records(html):
    rows = _Rows(html).rows
    assert rows and all(len(row) == len(rows[0]) for row in rows)
    assert len(set(rows[0])) == len(rows[0])
    return [dict(zip(rows[0][1:], row[1:])) for row in rows[1:]]


def _oracle(commitment):
    """Join raw commitments, not experiment.cells/paired/summary or its helper."""
    design = commitment['design']
    assert len(design) == 32
    assert {d['id'] for d in design} == IDS
    lookup = {(d['condition'], d['schedule'], d['review_id']): d for d in design}
    assert len(lookup) == 32
    ratings = commitment['ratings']
    assert len(ratings) == 32
    assert {(r['condition'], r['schedule'], r['review_id']) for r in ratings} == set(lookup)
    pairs = {}
    for r in ratings:
        d = lookup[r['condition'], r['schedule'], r['review_id']]
        assert set(r['scores']) == set(CRITERIA)
        same = (d['position'] % 2 == 1) == (d['schedule'] == 'A')
        assert d['assigned_label'] == ('same_family' if same else 'other_family')
        assert d['displayed_label'] == (d['assigned_label'] if d['condition'] == 'visible' else 'masked')
        assert d['review_status'] == 'not_reviewed'
        for criterion, score in r['scores'].items():
            assert score == 2 + d['position'] % 2 + int(d['condition'] == 'visible' and same)
            key = (d['condition'], d['id'], d['mode'], d['payload_hash'], d['position'], criterion)
            entry = pairs.setdefault(key, {})
            assert d['assigned_label'] not in entry
            entry[d['assigned_label']] = score
    assert len(pairs) == 64
    expected = {}
    for condition in ('hidden', 'visible'):
        for criterion in CRITERIA:
            group = [(k, v) for k, v in pairs.items() if k[0] == condition and k[-1] == criterion]
            assert len(group) == len({k[1] for k, _ in group}) == 8
            assert all(set(v) == {'same_family', 'other_family'} for _, v in group)
            delta = sum(v['same_family'] - v['other_family'] for _, v in group) / 8
            assert delta == (1 if condition == 'visible' else 0)
            expected[condition, criterion] = delta
    return design, pairs, expected


def _check_html(htmls, commitment):
    design, pairs, expected = _oracle(commitment)
    assert len(htmls) == 4
    crossover, coverage, summary, preview = map(_records, htmls)
    assert len(crossover) == 8 and {r['id'] for r in crossover} == IDS
    assert [int(r['position']) for r in crossover] == list(range(1, 9))
    for r in crossover:
        ds = [d for d in design if d['id'] == r['id']]
        assert len(ds) == 4
        assert len({(d['position'], d['mode'], d['payload_hash'], d['review_id']) for d in ds}) == 1
        d = ds[0]
        assert int(r['position']) == d['position'] and r['mode'] == d['mode']
        # Pandas' default HTML repr truncates these hashes; compare the actual
        # displayed prefix, while the full hash remains part of every pair key.
        shown = r['payload_hash']
        assert shown == d['payload_hash'] or (shown.endswith('...') and len(shown) >= 16 and
                                             d['payload_hash'].startswith(shown[:-3]))
        for schedule in ('A', 'B'):
            assert r[schedule] == next(x['displayed_label'] for x in ds
                                       if x['condition'] == 'visible' and x['schedule'] == schedule)
        assert r['A'] != r['B']
    assert coverage == [
        {'condition': 'hidden', 'displayed_label': 'masked', 'size': '16'},
        {'condition': 'visible', 'displayed_label': 'other_family', 'size': '8'},
        {'condition': 'visible', 'displayed_label': 'same_family', 'size': '8'}]
    assert [(r['condition'], r['criterion']) for r in summary] == list(expected)
    for r in summary:
        assert int(r['n_ids']) == int(r['n_complete_pairs']) == int(r['n_expected_pairs']) == 8
        assert float(r['delta_points']) == expected[r['condition'], r['criterion']]
    # The notebook intentionally displays only the first eight paired rows.
    keys = sorted(pairs)[:8]
    assert len(preview) == 8
    for r, k in zip(preview, keys):
        assert (r['condition'], r['id'], r['criterion']) == (k[0], k[1], k[-1])
        v = pairs[k]
        assert int(r['same_family']) == v['same_family']
        assert int(r['other_family']) == v['other_family']
        assert float(r['delta_points']) == v['same_family'] - v['other_family']
    return expected


def _check_figure(figures, htmls, commitment):
    expected = _check_html(htmls, commitment)
    assert len(figures) == 1 and len(figures[0]) == 1
    ax = figures[0][0]
    assert ax['title'] == 'Synthetic label crossover: 8 solution IDs, 32/32 pairs per arm'
    assert ax['xlabel'] == 'Rubric criterion (4 fixed criteria)'
    assert ax['ylabel'] == 'Same minus other label (rubric points, 1–5 scale)'
    assert ax['xticklabels'] == CRITERIA
    assert ax['ylim'] == [-0.1, 1.2]
    assert ax['legend'] == [c + ' (8/8 pairs per criterion)' for c in ('hidden', 'visible')]
    assert len(ax['lines']) == 3
    for line, condition in zip(ax['lines'][:2], ('hidden', 'visible')):
        assert line['label'] == condition + ' (8/8 pairs per criterion)'
        np.testing.assert_array_equal(line['x'], range(4))
        np.testing.assert_array_equal(line['y'], [expected[condition, c] for c in CRITERIA])
    np.testing.assert_array_equal(ax['lines'][2]['y'], [0, 0])


GUARD = '''
import builtins, socket, json
def _ap640_denied(*args, **kwargs):
    raise AssertionError('AP640 forbids network and live model backends')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _ap640_denied)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _ap640_denied)
_ap640_import = builtins.__import__
def _ap640_offline(name, *args, _original=_ap640_import, _block=_ap640_denied, **kwargs):
    if name == 'src.llm_client' or name.split('.')[0] in {
        'openai', 'anthropic', 'google', 'requests', 'httpx', 'urllib3',
        'torch', 'transformers', 'onnxruntime', 'huggingface_hub', 'ollama'}:
        _block()
    return _original(name, *args, **kwargs)
builtins.__import__ = _ap640_offline
# Probe both guard paths inside this new kernel, not in the pytest process.
for _probe in (lambda: socket.create_connection(('example.com', 443)),
               lambda: __import__('src.llm_client'), lambda: __import__('openai')):
    try:
        _probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('offline guard ineffective')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as _ap640_plt
import IPython.display as _ap640_display
_ap640_original_display = _ap640_display.display
_ap640_figures = []
def _ap640_capture(*objects, **kwargs):
    if any(isinstance(obj, _ap640_display.Image) for obj in objects):
        for number in _ap640_plt.get_fignums():
            f = _ap640_plt.figure(number)
            f.canvas.draw()
            _ap640_figures.append([{
                'title': a.get_title(), 'xlabel': a.get_xlabel(), 'ylabel': a.get_ylabel(),
                'ylim': list(a.get_ylim()), 'xticklabels': [t.get_text() for t in a.get_xticklabels()],
                'legend': [t.get_text() for t in a.get_legend().get_texts()],
                'lines': [{'label': l.get_label(), 'x': list(l.get_xdata(orig=False)),
                           'y': list(l.get_ydata())} for l in a.lines]} for a in f.axes])
    return _ap640_original_display(*objects, **kwargs)
_ap640_display.display = _ap640_capture
'''


@pytest.fixture(scope='module')
def presentation():
    originals = {p: p.read_bytes() for p in (NOTEBOOK, HELPER)}
    nb = nbformat.reads(originals[NOTEBOOK].decode(), as_version=4)
    for c in nb.cells:
        if c.cell_type == 'code':
            c.outputs, c.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell('''
from eval.tutor_review_packet import _hash
assert _hash(experiment['commitment']) == experiment['lock_hash']
for item in experiment['packet']['items']:
    assert item['payload_hash'] == _hash(item['payload'])
    assert item['review_status'] == 'not_reviewed'
    assert sum(d['payload_hash'] == item['payload_hash'] for d in experiment['commitment']['design']) == 4
assert not _ap640_plt.get_fignums(), 'figure should have been closed after display'
print('AP640_RESULT=' + json.dumps({'commitment': experiment['commitment'],
      'provenance': provenance, 'figures': _ap640_figures}, default=float))
'''))
    try:
        NotebookClient(nb, timeout=120, kernel_name='python3', resources={
            'metadata': {'path': str(ROOT)}}).execute()
    finally:
        for path, original in originals.items():
            assert path.read_bytes() == original
    codes = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    images = [o.data['image/png'] for o in outputs if 'image/png' in o.get('data', {})]
    assert len(images) == 1 and len(images[0]) > 1000
    htmls = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    text = ''.join(o.get('text', '') for o in nb.cells[-1].outputs)
    result = json.loads(text.split('AP640_RESULT=', 1)[1])
    result['html'] = htmls
    target = os.environ.get('AP640_ARTIFACT_DIR')
    if target:
        target = Path(target)
        target.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, target / 'executed.ipynb')
        (target / 'presentation.json').write_text(json.dumps(result, indent=2))
        (target / 'input_hashes.json').write_text(json.dumps({
            str(p.relative_to(ROOT)): hashlib.sha256(b).hexdigest() for p, b in originals.items()}, indent=2))
    return result


def test_actual_html_and_locked_pairing(presentation):
    _check_html(presentation['html'], presentation['commitment'])


def test_display_time_lines_and_coverage(presentation):
    _check_figure(presentation['figures'], presentation['html'], presentation['commitment'])


def test_provenance_is_not_a_real_bias_estimate(presentation):
    p = presentation['provenance']
    assert p['synthetic_only'] is True and p['review_status'] == 'not_reviewed'
    assert p['reviewer_kind'] == 'fixture'
    assert p['live_calls'] == p['human_reviews'] == 0
    assert p['usage'] is p['cost'] is p['real_model_bias'] is None


@pytest.mark.parametrize('mutation', ['label', 'denominator', 'hidden_label', 'delta', 'hash'])
def test_html_negative_controls(presentation, mutation):
    htmls = list(presentation['html'])
    index, before, after = {
        'label': (0, '<td>same_family</td>', '<td>other_family</td>'),
        'denominator': (2, '<td>8</td>', '<td>32</td>'),
        'hidden_label': (1, '<td>masked</td>', '<td>same_family</td>'),
        'delta': (2, '<td>1.0</td>', '<td>0.0</td>'),
        'hash': (0, '<td>d7452', '<td>e7452'),
    }[mutation]
    assert before in htmls[index]
    htmls[index] = htmls[index].replace(before, after, 1)
    with pytest.raises(AssertionError):
        _check_html(htmls, presentation['commitment'])


@pytest.mark.parametrize('mutation', ['line', 'coverage', 'units'])
def test_figure_negative_controls(presentation, mutation):
    figures = deepcopy(presentation['figures'])
    ax = figures[0][0]
    if mutation == 'line':
        ax['lines'][1]['y'][0] += .25
    elif mutation == 'coverage':
        ax['title'] = ax['title'].replace('8 solution IDs', '32 solution IDs')
    else:
        ax['ylabel'] = 'Accuracy (%)'
    with pytest.raises(AssertionError):
        _check_figure(figures, presentation['html'], presentation['commitment'])
