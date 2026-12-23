"""AP684: verify actual clean-kernel HTML/figure, not helper summaries."""
from copy import deepcopy
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import sys
import tempfile

import nbformat
import numpy as np
import pandas as pd
import pytest
from nbclient import NotebookClient
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpec

from eval.chain_eval import RUBRIC_CRITERIA
from examples.tutor_mode_confounded_agreement_offline import (
    build_fixture, paired_frame, summarize_pairs,
)

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/tutor_mode_confounded_agreement_offline.ipynb"
TOL = 0.00005  # summary.round(4), absolute tolerance; no relative allowance


class Rows(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.text = [], [], None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag in ("td", "th"):
            self.text = ""

    def handle_data(self, data):
        if self.text is not None:
            self.text += data

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.text is not None:
            self.row.append(self.text.strip())
            self.text = None
        if tag == "tr":
            self.rows.append(self.row)


def pearson(x, y):
    # Direct centered-products oracle, never compute_judge_agreement/summary.
    a, b = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    a, b = a - a.mean(), b - b.mean()
    return float(a @ b / math.sqrt(float(a @ a) * float(b @ b)))


def check_html(summary_html, counts_html, paired):
    rows = Rows(summary_html).rows
    header = rows[0][1:]
    records = [dict(zip(header, row[1:], strict=True)) for row in rows[1:]]
    assert len(records) == 15
    assert len({(r['mode'], r['criterion']) for r in records}) == 15
    assert paired['id'].nunique() == 4
    assert len(paired) == 8
    for r in records:
        assert r['mode'] in ('pooled', 'hint', 'full')
        assert r['criterion'] in ('overall_cells', *RUBRIC_CRITERIA)
        g = paired if r['mode'] == 'pooled' else paired[paired['mode'] == r['mode']]
        criteria = RUBRIC_CRITERIA if r['criterion'] == 'overall_cells' else [r['criterion']]
        x = g[[f'{c}_reference' for c in criteria]].to_numpy().ravel()
        y = g[[f'{c}_judge' for c in criteria]].to_numpy().ravel()
        expected = dict(n_identity_pairs=len(g), n_pairs=len(x),
                        pearson=pearson(x, y),
                        spearman=pearson(pd.Series(x).rank(), pd.Series(y).rank()),
                        exact_agreement=float(np.mean(x == y)),
                        within_one_agreement=float(np.mean(abs(x-y) <= 1)),
                        mae=float(np.mean(abs(x-y))), reference_mean=float(x.mean()),
                        judge_mean=float(y.mean()))
        for key, value in expected.items():
            assert float(r[key]) == pytest.approx(value, abs=TOL, rel=0), (r, key)
        assert r['correlation_undefined_reason'] == 'None'
        assert expected['pearson'] == pytest.approx(.8 if r['mode'] == 'pooled' else -1)
        assert expected['spearman'] == pytest.approx(.6 if r['mode'] == 'pooled' else -1)
        assert expected['exact_agreement'] == 0 and expected['mae'] == 1
    # Multi-index HTML uses a rowspan for config; parse actual visible cells.
    data = Rows(counts_html).rows[2:]
    config = None
    counts = {}
    for row in data:
        if len(row) == 3:
            config, mode, count = row
        else:
            assert len(row) == 2
            mode, count = row
        assert (config, mode) not in counts
        counts[config, mode] = int(count)
    expected_counts = paired.groupby(['config', 'mode']).size().to_dict()
    assert counts == expected_counts
    assert sum(counts.values()) == 8  # identity pairs, NOT 32 independent questions


@pytest.fixture(scope='module')
def rendered():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    # Inspect the exact figure produced by the notebook, even after plt.close.
    nb.cells.append(nbformat.v4.new_code_cell('''import json
ax = fig.axes[0]
print("AP684_FIG=" + json.dumps({
 "offsets": [c.get_offsets().tolist() for c in ax.collections],
 "sizes": [c.get_sizes().tolist() for c in ax.collections],
 "labels": [c.get_label() for c in ax.collections],
 "lines": [{"x": l.get_xdata().tolist(), "y": l.get_ydata().tolist(), "label": l.get_label(), "style": l.get_linestyle()} for l in ax.lines],
 "xlabel": ax.get_xlabel(), "ylabel": ax.get_ylabel(), "title": ax.get_title(),
 "legend": [t.get_text() for t in ax.get_legend().get_texts()],
 "xlim": list(ax.get_xlim()), "ylim": list(ax.get_ylim())}))'''))
    with tempfile.TemporaryDirectory(prefix='ap684-kernel-') as directory:
        km = KernelManager()
        km._kernel_spec = KernelSpec(argv=[sys.executable, '-m', 'ipykernel_launcher', '-f', '{connection_file}'],
                                    display_name='AP684 temporary', language='python', resource_dir=directory)
        try:
            NotebookClient(nb, km=km, timeout=120, resources={'metadata': {'path': str(ROOT)}}).execute()
        finally:
            if km.has_kernel:
                km.shutdown_kernel(now=True)
    outputs = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    html = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    assert len(html) == 2
    text = ''.join(o.get('text', '') for o in outputs)
    plot = json.loads(text.split('AP684_FIG=')[1].splitlines()[0])
    packet, left, right = build_fixture()
    paired = paired_frame(packet, left, right)
    return nb, html, paired, plot


def test_actual_clean_kernel_html_and_warnings(rendered):
    nb, html, paired, _ = rendered
    check_html(*html, paired)
    visible = '\n'.join(c.source for c in nb.cells if c.cell_type == 'markdown')
    assert 'Synthetic only' in visible and 'not_reviewed' in visible
    assert '32 cell pairs are not independent' in visible
    assert 'No actual self-rating, LLM-judge or human review' in visible
    assert '20-question evaluation and independent review remain open' in visible


@pytest.mark.parametrize('fault', ['swap_modes', 'identity_summary', 'identity_counts', 'pearson', 'spearman'])
def test_html_only_mutations_fail_with_unchanged_helper(rendered, fault):
    _, original, paired, _ = rendered
    html = deepcopy(original)
    before = summarize_pairs(paired)
    if fault == 'swap_modes':
        html[0] = html[0].replace('<td>hint</td>', '<td>TEMP</td>').replace('<td>full</td>', '<td>hint</td>').replace('<td>TEMP</td>', '<td>full</td>')
    elif fault == 'identity_summary':
        html[0] = html[0].replace('<td>8</td>', '<td>32</td>', 1)
    elif fault == 'identity_counts':
        html[1] = html[1].replace('<td>4</td>', '<td>16</td>', 1)
    else:
        old = '<td>0.8</td>' if fault == 'pearson' else '<td>0.6</td>'
        html[0] = html[0].replace(old, '<td>0.1234</td>', 1)
    assert html != original
    with pytest.raises(AssertionError):
        check_html(*html, paired)
    pd.testing.assert_frame_equal(before, summarize_pairs(paired))


def test_keyed_pair_order_and_rendered_summary(rendered):
    _, html, paired, _ = rendered
    packet, left, right = build_fixture()
    reordered = paired_frame(packet, left[::-1], right[3:] + right[:3])
    pd.testing.assert_frame_equal(paired, reordered)
    pd.testing.assert_frame_equal(summarize_pairs(paired), summarize_pairs(reordered))
    check_html(*html, reordered)


def test_actual_figure_data_baselines_units_and_denominators(rendered):
    nb, _, paired, plot = rendered
    criterion = RUBRIC_CRITERIA[0]
    assert len(plot['offsets']) == 2
    for i, mode in enumerate(('hint', 'full')):
        g = paired[paired['mode'] == mode]
        points = g.groupby([f'{criterion}_reference', f'{criterion}_judge']).size()
        np.testing.assert_array_equal(plot['offsets'][i], list(points.index))
        np.testing.assert_array_equal(plot['sizes'][i], points.to_numpy() * 100)
        assert plot['labels'][i] == f'{mode}: n=4 identity pairs (2 per point)'
        assert plot['labels'][i] in plot['legend']
        assert g[f'{criterion}_reference'].mean() == (1.5 if mode == 'hint' else 4.5)
    assert plot['lines'] == [dict(x=[1, 5], y=[1, 5], label='Equal scores (not a fitted line)', style='--')]
    assert plot['lines'][0]['label'] in plot['legend']
    assert plot['xlabel'] == f'Synthetic reference {criterion} (rubric points, 1–5)'
    assert plot['ylabel'] == f'Synthetic judge {criterion} (rubric points, 1–5)'
    assert plot['xlim'] == plot['ylim'] == [.7, 5.3]
    assert 'not_reviewed' in plot['title'] and 'n=8 pairs' in plot['title']
    images = [o.data['image/png'] for c in nb.cells for o in c.get('outputs', []) if 'image/png' in o.get('data', {})]
    assert images
