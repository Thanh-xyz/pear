"""AP601: independent semantic oracles for displayed outputs, entirely offline.

Do not invoke the older notebook execution test: it writes into AP491.
The original notebook and its saved outputs are read-only inputs here.
"""
import base64
from copy import deepcopy
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/chain_analysis_schema_control_offline.ipynb'
SOLUTION = 'Nhân hai vế với 2. Đáp án: 2'
CONFIGS = ('C2', 'C2-mix')
# Authored expectations, not computed by run_controls/fixture/select.
CASES = {
    'missing_field': (False, 'not_applicable', 'None', 'analyze_invalid_schema', 1, 0),
    'wrong_type': (False, 'not_applicable', 'None', 'analyze_invalid_schema', 1, 0),
    'whitespace': (False, 'not_applicable', 'None', 'analyze_invalid_schema', 1, 0),
    'valid_accept': (True, 'correct_by_fixture_design', 'True', 'verify_accepted', 3, 1),
    'wrong_plan_accept': (True, 'wrong_by_fixture_design', 'True', 'verify_accepted', 3, 1),
    'same_solution_reject': (True, 'correct_by_fixture_design', 'False', 'verify_rejected_budget', 3, 1),
    'same_solution_bad_json': (True, 'correct_by_fixture_design', 'None', 'verify_unknown', 3, 1),
    'reject_then_accept': (True, 'correct_by_fixture_design', 'True', 'verify_accepted', 5, 2),
}


class TableParser(HTMLParser):
    """Read actual HTML cells, retaining None as a string (never fillna(False))."""
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('td', 'th'):
            self.cell = ''

    def handle_data(self, text):
        if self.cell is not None:
            self.cell += text

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == 'tr':
            self.rows.append(self.row)
            self.row = None


def tables(nb):
    result = []
    for cell in nb.cells:
        for output in cell.get('outputs', []):
            html = output.get('data', {}).get('text/html')
            if html:
                parser = TableParser()
                parser.feed(html)
                header, *body = parser.rows
                assert len(header) == len(set(header))
                assert all(len(row) == len(header) for row in body)
                result.append([dict(zip(header[1:], row[1:])) for row in body])
    assert len(result) == 4
    return result


def keyed(rows):
    keys = [(row['case_id'], row['config']) for row in rows]
    assert len(keys) == len(set(keys)), 'duplicate displayed case/config'
    return dict(zip(keys, rows))


def assert_row(row, case, config, *, full):
    schema, design, verdict, stop, calls, loops = CASES[case]
    assert (row['case_id'], row['config']) == (case, config)
    assert row['verify_passed'] == verdict
    assert row['stop'] == stop
    assert int(row['calls']) == calls
    assert int(row['verify_loops']) == loops
    if full:
        assert row['schema_valid'] == str(schema)
        assert row['plan_design'] == design
        assert row['review_status'] == 'not_reviewed'
        assert row['model_quality'] == 'unknown'
    if 'solved_text' in row:
        assert row['solved_text'] == SOLUTION


def assert_tables(nb):
    full, filtered, trace, comparison = tables(nb)
    index = keyed(full)
    assert set(index) == {(case, config) for case in CASES for config in CONFIGS}
    assert sum(int(row['calls']) for row in full) == 40
    for (case, config), row in index.items():
        assert_row(row, case, config, full=True)
    assert len(filtered) == 1
    assert_row(filtered[0], 'wrong_plan_accept', 'C2-mix', full=True)
    expected_cases = {'valid_accept', 'same_solution_reject',
                      'same_solution_bad_json', 'reject_then_accept'}
    pair = keyed(comparison)
    assert set(pair) == {(case, config) for case in expected_cases for config in CONFIGS}
    for (case, config), row in pair.items():
        assert_row(row, case, config, full=False)
    assert len(trace) == 3
    assert [row['step'] for row in trace] == ['analyze', 'solve', 'verify']
    assert [row['tier'] for row in trace] == ['flash', 'pro', 'flash']
    assert [row['attempt'] for row in trace] == ['1', '1', '1']
    assert all(row['error'] == 'None' for row in trace)
    assert trace[0]['text'].startswith('{"dang_bai":')
    assert trace[0]['parsed_json'].startswith("{'dang_bai':")
    assert trace[1]['text'] == SOLUTION and trace[1]['parsed_json'] == 'None'
    assert json.loads(trace[2]['text']) == {'hop_le': True, 'loi': ''}
    assert trace[2]['parsed_json'] == "{'hop_le': True, 'loi': ''}"
    assert all(len(row['prompt']) > 30 and row['prompt'] != 'None' for row in trace)
    return full


def histogram_pixels(nb, rows):
    """Decode bar heights in the *displayed* PNG, including saved outputs.

    Default matplotlib C0/C1 colors identify the two legend groups. Legend
    swatches are excluded by their high position; four baseline-aligned bars
    per group must encode 3/3/1/1, normalized by eight displayed runs/group.
    This inspects rendered data, not PNG presence or saved/new image equality.
    """
    images = [o.data['image/png'] for c in nb.cells for o in c.get('outputs', [])
              if 'image/png' in o.get('data', {})]
    assert len(images) == 1
    image = Image.open(BytesIO(base64.b64decode(images[0]))).convert('RGB')
    for config, color in zip(CONFIGS, [(31, 119, 180), (255, 127, 14)]):
        columns = []
        for x in range(image.width):
            ys = [y for y in range(image.height) if image.getpixel((x, y)) == color]
            # A real bar reaches the common lower plotting baseline.
            if ys and max(ys) > image.height * .7:
                bottom = max(ys)
                top = bottom
                # Ignore disconnected legend pixels sharing this x coordinate.
                while top > 0 and image.getpixel((x, top - 1)) == color:
                    top -= 1
                columns.append((x, top, bottom))
        groups = []
        for col in columns:
            if not groups or col[0] != groups[-1][-1][0] + 1:
                groups.append([])
            groups[-1].append(col)
        assert len(groups) == 4
        heights = [max(c[2] for c in g) - min(c[1] for c in g) + 1 for g in groups]
        assert max(max(c[2] for c in g) for g in groups) - min(max(c[2] for c in g) for g in groups) <= 1
        subset = [r for r in rows if r['config'] == config]
        assert len(subset) == 8
        stops = ['analyze_invalid_schema', 'verify_accepted', 'verify_rejected_budget', 'verify_unknown']
        counts = [sum(r['stop'] == stop for r in subset) for stop in stops]
        assert counts == [3, 3, 1, 1]
        assert [h / sum(heights) * len(subset) for h in heights] == pytest.approx(counts, abs=.025)


@pytest.fixture(scope='module')
def notebooks(tmp_path_factory):
    out = tmp_path_factory.mktemp('AP601')
    before = NOTEBOOK.read_bytes()
    saved = nbformat.reads(before.decode(), as_version=4)
    clean = deepcopy(saved)
    old = "OUT = ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP491'"
    assert sum(c.source.count(old) for c in clean.cells) == 1
    for cell in clean.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
            cell.source = cell.source.replace(old, f'OUT = Path({str(out)!r})')
    # Persistent guards encompass every notebook cell, not just run_controls.
    guard = """from notebooks.chain_analysis_schema_control_view import offline_guard
_ap601_guard = offline_guard()
_ap601_guard.__enter__()
import socket
import src.chains.chain as _chain
for _probe in (lambda: socket.create_connection(('example.invalid', 443)),
               lambda: _chain._default_client_factory('pro')):
    try:
        _probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('offline guard failed open')
"""
    clean.cells.insert(0, nbformat.v4.new_code_cell(guard))
    executed = NotebookClient(clean, timeout=120, kernel_name='python3',
                              resources={'metadata': {'path': str(ROOT)}}).execute()
    assert NOTEBOOK.read_bytes() == before
    assert {p.name for p in out.iterdir()} == {'stopping_gates.png', 'fixture.json', 'replay.json', 'gates.json'}
    assert len(json.loads((out / 'replay.json').read_text())) == 16
    for nb in (saved, executed):
        nbformat.validate(nb)
        assert not any(o.output_type == 'error' for c in nb.cells for o in c.get('outputs', []))
    return saved, executed


@pytest.mark.parametrize('version', [0, 1], ids=['saved', 'clean-kernel'])
def test_displayed_tables_and_stopping_histogram(notebooks, version):
    nb = notebooks[version]
    histogram_pixels(nb, assert_tables(nb))


@pytest.mark.parametrize('mutation', ['unknown_to_false', 'case_config_swap'])
@pytest.mark.parametrize('version', [0, 1], ids=['saved', 'clean-kernel'])
def test_output_oracle_rejects_corruption(notebooks, version, mutation):
    corrupted = deepcopy(notebooks[version])
    outputs = [o for c in corrupted.cells for o in c.get('outputs', [])
               if 'text/html' in o.get('data', {})]
    target = outputs[3] if mutation == 'unknown_to_false' else outputs[0]
    old, new = ('<td>None</td>', '<td>False</td>') if mutation == 'unknown_to_false' else ('<td>C2</td>', '<td>C2-mix</td>')
    assert old in target.data['text/html']
    target.data['text/html'] = target.data['text/html'].replace(old, new, 1)
    with pytest.raises(AssertionError):
        assert_tables(corrupted)
