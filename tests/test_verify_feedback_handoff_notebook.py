"""Compare saved AND freshly executed output tables with actual AP323 ledger."""
from copy import deepcopy
from hashlib import sha256
from html import unescape
from pathlib import Path
import re
from xml.etree import ElementTree

import nbformat
from nbclient import NotebookClient
import pytest

from examples.verify_feedback_handoff_offline import make_case, run_example
from notebooks.verify_feedback_handoff_view import build_view

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/verify_feedback_handoff_offline.ipynb"


@pytest.fixture(scope="module", params=[False, True], ids=["saved", "clean-kernel"])
def notebook(request):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    if request.param:
        nb = NotebookClient(nb, timeout=180, resources={"metadata": {"path": str(ROOT)}}).execute()
    assert all(cell.get("execution_count") is not None for cell in nb.cells if cell.cell_type == "code")
    assert not any(o.output_type == "error" for c in nb.cells for o in c.get("outputs", []))
    return nb


def outputs(nb):
    return [o.get("data", {}) for c in nb.cells for o in c.get("outputs", [])]


def table_records(html):
    """Read pandas' XML-compatible table output without optional lxml/bs4."""
    table = ElementTree.fromstring(html)
    columns = [cell.text or '' for cell in table.findall('./thead/tr/th')]
    return [dict(zip(columns, [''.join(cell.itertext()) for cell in row.findall('td')]))
            for row in table.findall('./tbody/tr')]


def test_actual_rendered_tables_and_prompts_reconcile_with_ledger(notebook):
    data = outputs(notebook)
    ledger = next(d["application/json"]["records"] for d in data
                  if d.get("application/json", {}).get("kind") == "AP698_ledger")
    summary = next(d["application/json"]["records"] for d in data
                   if d.get("application/json", {}).get("kind") == "AP698_summary")
    html = [d["text/html"] for d in data if "text/html" in d]
    # Read visible HTML table too, not just the companion machine-readable MIME.
    visible = table_records(next(h for h in html if 'prompt_sha256' in h))
    assert visible == [{key: str(value) for key, value in row.items()} for row in ledger]
    visible_summary = table_records(next(h for h in html if '<table' in h and 'prompt_sha256' not in h))
    assert visible_summary == [{key: str(value) for key, value in row.items()} for row in summary]
    prompt_html = next(h for h in html if '<details>' in h)
    shown = [unescape(text) for text in re.findall(r'<pre>(.*?)</pre>', prompt_html, re.S)]
    payload = run_example()
    assert len(ledger) == len(shown) == payload['calls'] == 56
    assert len(summary) == payload['invocations'] == 8
    for n, run in enumerate(payload['runs']):
        s = summary[n]
        assert (s['pair_id'], s['invocation'], s['calls'], s['foreign_marker_count']) == (n // 2 + 1, n + 1, 7, 0)
        assert s['tag'] == run['case']['tag'] and s['config'] == run['config']
        for k, (call, trace) in enumerate(zip(run['calls'], run['result']['traces'])):
            row, prompt = ledger[n * 7 + k], call['prompt']
            assert shown[n * 7 + k] == prompt
            assert row['prompt_sha256'] == sha256(prompt.encode()).hexdigest()
            for key in ('step', 'attempt'):
                assert row[key] == trace[key]
            assert row['tier'] == trace['tier'] == call['tier']
            assert row['invocation'] == n + 1 and row['pair_id'] == n // 2 + 1
            assert row['pair'] == ' → '.join(run['pair'])
            assert row['tag'] == call['tag'] and row['config'] == run['config']
            assert row['transport_call'] == (n % 2) * 7 + k + 1
            assert row['review_status'] == 'not_reviewed'
            assert row['foreign_marker_count'] == 0
            for letter in ('A', 'B'):
                for i, feedback in enumerate(make_case('AP323_' + letter)['feedback'], 1):
                    count = prompt.count(feedback)
                    assert row[f'{letter}{i}'] == count
                    assert count == int(trace['step'] == 'solve' and trace['attempt'] == i + 1 and call['tag'] == 'AP323_' + letter)
            assert row['literal_question_slot_count'] == int(trace['step'] == 'solve' and trace['attempt'] > 1)


def test_prompt_expander_escapes_untrusted_html():
    payload = deepcopy(run_example())
    payload['runs'][0]['calls'][0]['prompt'] = '<script>alert("x")</script> & {"kiểm": "tiếng Việt"}'
    html = build_view(payload)['prompts_html']
    assert '<script>' not in html and '&lt;script&gt;' in html
    assert unescape(re.search(r'<pre>(.*?)</pre>', html, re.S)[1]) == payload['runs'][0]['calls'][0]['prompt']
