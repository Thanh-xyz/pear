"""AP693: clean-kernel HTML and accounting, with offline transport guards."""
from copy import deepcopy
from io import StringIO
from pathlib import Path
import json

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples.demo_tour_offline import run_tour
from notebooks.demo_ten_question_tour_view import tour_tables

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/demo_ten_question_tour_offline.ipynb'
GUARD = '''
import socket, builtins, httpx
def denied(*args, **kwargs):
    raise AssertionError('Network/model/download/server forbidden')
for name in ('connect', 'connect_ex', 'bind', 'listen', 'sendto'):
    setattr(socket.socket, name, denied)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
    setattr(socket, name, denied)
httpx.HTTPTransport.handle_request = denied
httpx.AsyncHTTPTransport.handle_async_request = denied
_original_import = builtins.__import__
def guarded(name, *args, _original=_original_import, _denied=denied, **kwargs):
    if name.split('.')[0] in {'transformers', 'sentence_transformers', 'huggingface_hub', 'gradio', 'uvicorn', 'openai'}:
        _denied()
    return _original(name, *args, **kwargs)
builtins.__import__ = guarded
'''


def execute_clean():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    NotebookClient(nb, timeout=120, kernel_name='python3',
                   resources={'metadata': {'path': str(ROOT)}}).execute()
    nb.cells.pop(0)
    return nb


def html_tables(nb):
    tables = {}
    for cell in nb.cells:
        for out in cell.get('outputs', []):
            assert out.output_type != 'error'
            html = out.get('data', {}).get('text/html', '')
            for table_id in ('tour-full', 'tour-hint', 'tour-summary', 'tour-repeat'):
                if f'id="{table_id}"' in html:
                    tables[table_id] = pd.read_html(StringIO(html), keep_default_na=False,
                                                   converters={'id': str})[0]
    return tables


def test_clean_kernel_html_and_saved_output():
    actual = execute_clean()
    fresh = html_tables(actual)
    saved = html_tables(nbformat.read(NOTEBOOK, as_version=4))
    assert set(fresh) == set(saved) == {'tour-full', 'tour-hint', 'tour-summary', 'tour-repeat'}
    expected, summary = tour_tables([run_tour('full'), run_tour('hint')])
    for mode in ('full', 'hint'):
        frame = fresh[f'tour-{mode}']
        wanted = expected.loc[expected['mode'].eq(mode)].reset_index(drop=True)
        pd.testing.assert_frame_equal(frame, wanted, check_dtype=False)
        pd.testing.assert_frame_equal(frame, saved[f'tour-{mode}'], check_dtype=False)
        assert len(frame) == 10
        for trace in frame.trace_step_tier:
            assert all(set(step) <= {'step', 'tier'} for step in json.loads(trace))
    pd.testing.assert_frame_equal(fresh['tour-summary'], summary, check_dtype=False)
    repeat = expected.loc[expected['id'].isin(['01', '10']),
                          ['mode', 'id', 'question_sha256', 'cached', 'generator_calls_delta']].reset_index(drop=True)
    pd.testing.assert_frame_equal(fresh['tour-repeat'], repeat, check_dtype=False)
    for key in fresh:
        pd.testing.assert_frame_equal(fresh[key], saved[key], check_dtype=False)
    text = json.dumps([c.get('outputs', []) for c in actual.cells])
    for forbidden in ('FIXTURE_ONLY', 'parsed_json', 'ke_hoach', 'solution', 'prompt'):
        assert forbidden not in text


@pytest.mark.parametrize('mutation', ['cached', 'count', 'trace'])
def test_manifest_mutations_rejected(mutation):
    tours = deepcopy([run_tour('full'), run_tour('hint')])
    if mutation == 'cached':
        tours[0]['turns'][-1]['cached'] = False
    elif mutation == 'count':
        tours[0]['generator_calls'] += 1
    else:
        tours[0]['turns'][0]['trace'][0]['content'] = 'internal sentinel'
    with pytest.raises(AssertionError):
        tour_tables(tours)
