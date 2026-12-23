"""Saved clean-kernel outputs and synthetic helper parity for AP116."""
import ast
import base64
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path

import nbformat
import pandas as pd
import pytest

from eval.chain_paired_bootstrap import compare_chain_paired_bootstrap

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP116'
NOTEBOOK = ROOT / 'notebooks/58_chain_paired_uncertainty_offline.ipynb'


def load(name):
    return json.loads((ART / name).read_text(), parse_constant=lambda x: pytest.fail(x))


def test_notebook_imports_helper_without_bootstrap_implementation_or_live_calls():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    tree = ast.parse(code)
    imports = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert any(n.module == 'eval.chain_paired_bootstrap' and
               any(a.name == 'compare_chain_paired_bootstrap' for a in n.names) for n in imports)
    functions = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
    assert functions == ['strict_json']
    for forbidden in ['run_chain', 'default_rng', 'quantile', 'resample', 'requests',
                      'httpx', 'subprocess', 'socket', 'openai', 'transformers']:
        assert forbidden not in code
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and
             isinstance(n.func, ast.Name) and n.func.id == 'compare_chain_paired_bootstrap']
    assert len(calls) == 1
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in cells)
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum(o.output_type == 'display_data' for c in cells for o in c.outputs) >= 5


def test_strict_fixture_provenance_helper_and_csv_parity():
    fixture, result, provenance = load('fixture.json'), load('result.json'), load('provenance.json')
    assert hashlib.sha256((ART / 'fixture.json').read_bytes()).hexdigest() == provenance['fixture_sha256']
    assert hashlib.sha256((ROOT / 'eval/chain_paired_bootstrap.py').read_bytes()).hexdigest() == provenance['helper_sha256']
    assert {r['review_status'] for r in fixture['records']} == {'not_reviewed'}
    assert fixture['synthetic'] is True
    expected = compare_chain_paired_bootstrap(fixture['records'], left_config='C2',
        right_config='C2-mix', group_manifest=fixture['group_manifest'],
        seed=fixture['seed'], n_bootstrap=fixture['n_bootstrap'])
    assert result == expected
    assert result['n_strata'] == 3
    metrics = pd.read_csv(ART / 'metrics.csv')
    coverage = pd.read_csv(ART / 'coverage.csv')
    assert len(metrics) == 6 and len(coverage) == 3
    for row in expected['rows']:
        c = coverage.loc[
            coverage.split.eq(row['split']) & coverage['mode'].eq(row['mode'])].iloc[0]
        for field in ['n_matched', 'n_pair_graded', 'n_error', 'n_unknown', 'n_left_only', 'n_right_only']:
            assert c[field] == row['comparison'][field]
        for metric in ['accuracy', 'cost']:
            actual = metrics.loc[metrics.split.eq(row['split']) & metrics['mode'].eq(row['mode']) & metrics.metric.eq(metric)].iloc[0]
            for key in ['delta', 'ci95_low', 'ci95_high', 'n_eligible_pairs', 'n_eligible_groups', 'coverage_of_paired', 'coverage_of_union']:
                value = row['bootstrap'][metric][key]
                assert pd.isna(actual[key]) if value is None else actual[key] == pytest.approx(value)
            if row['split'] == 'synthetic-a':
                assert row['bootstrap'][metric]['n_eligible_pairs'] == (4 if metric == 'accuracy' else 5)
                assert row['bootstrap'][metric]['n_eligible_groups'] == (2 if metric == 'accuracy' else 3)
                assert row['bootstrap'][metric]['delta'] == pytest.approx(.25 if metric == 'accuracy' else -.0032)
    assert (ART / 'paired_ci.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    assert (ART / 'paired_ci.png').stat().st_size > 10000
    assert 'Synthetic' in (ART / 'report.md').read_text()


class TableParser(HTMLParser):
    """Read actual saved pandas HTML cells without an optional HTML dependency."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('th', 'td'):
            self.cell = ''

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def test_saved_ci_png_and_rendered_table_values_match_helper():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    images = [o.data['image/png'] for o in nb.cells[4].outputs
              if 'image/png' in o.get('data', {})]
    assert len(images) == 1
    decoded = base64.b64decode(images[0], validate=False)
    assert len(decoded) > 10000
    assert decoded.startswith(b'\x89PNG\r\n\x1a\n')
    assert decoded == (ART / 'paired_ci.png').read_bytes()

    tables = []
    for output in nb.cells[3].outputs:
        if 'text/html' in output.get('data', {}):
            parser = TableParser()
            parser.feed(output.data['text/html'])
            header, *rows = parser.rows
            tables.append([dict(zip(header[1:], row[1:])) for row in rows])
    assert [len(table) for table in tables] == [3, 3, 3]
    fixture = load('fixture.json')
    expected = compare_chain_paired_bootstrap(fixture['records'], left_config='C2',
        right_config='C2-mix', group_manifest=fixture['group_manifest'],
        seed=fixture['seed'], n_bootstrap=fixture['n_bootstrap'])
    coverage, *metric_tables = tables
    rendered_metrics = [row for table in metric_tables for row in table]
    assert {(r['split'], r['mode'], r['metric']) for r in rendered_metrics} == {
        (r['split'], r['mode'], metric) for r in expected['rows']
        for metric in ('accuracy', 'cost')}
    for row in expected['rows']:
        shown_coverage = [r for r in coverage if
                          (r['split'], r['mode']) == (row['split'], row['mode'])]
        assert len(shown_coverage) == 1
        for field, value in shown_coverage[0].items():
            if field not in ('split', 'mode'):
                assert int(value) == row['comparison'][field]
        for metric in ('accuracy', 'cost'):
            shown = [r for r in rendered_metrics if (r['split'], r['mode'], r['metric']) ==
                     (row['split'], row['mode'], metric)]
            assert len(shown) == 1
            assert shown[0]['unit'] == row['bootstrap'][metric]['unit']
            assert int(shown[0]['n_matched']) == row['bootstrap']['n_paired']
            for key in ('delta', 'ci95_low', 'ci95_high', 'n_eligible_pairs',
                        'n_eligible_groups', 'coverage_of_paired', 'coverage_of_union'):
                value = row['bootstrap'][metric][key]
                if value is None:
                    assert shown[0][key] in ('NaN', 'NA', 'None')
                else:
                    assert float(shown[0][key]) == pytest.approx(value, abs=1e-6)
