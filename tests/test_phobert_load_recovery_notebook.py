"""Run All in a fresh kernel and inspect actual HTML, not source strings."""
import builtins
from html.parser import HTMLParser
from pathlib import Path
import socket
import sys

import nbformat
from nbclient import NotebookClient
import numpy as np
import pandas as pd
import pytest

from notebooks.phobert_load_recovery_view import run_recovery_demo
from src.routers import phobert_checkpoint


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/phobert_load_recovery_offline.ipynb"


def html_table(html):
    class TableParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.rows, self.row, self.text = [], [], None

        def handle_starttag(self, tag, attrs):
            if tag == 'tr':
                self.row = []
            if tag in ('th', 'td'):
                self.text = ''

        def handle_data(self, data):
            if self.text is not None:
                self.text += data

        def handle_endtag(self, tag):
            if tag in ('th', 'td'):
                self.row.append(self.text.strip())
                self.text = None
            if tag == 'tr':
                self.rows.append(self.row)
    parser = TableParser()
    parser.feed(html)
    # Drop the pandas display index, retaining actual column names and cells.
    frame = pd.DataFrame([r[1:] for r in parser.rows[1:]], columns=parser.rows[0][1:])
    for col in frame:
        if frame[col].isin(['True', 'False']).all():
            frame[col] = frame[col].map({'True': True, 'False': False})
        else:
            try:
                frame[col] = pd.to_numeric(frame[col])
            except ValueError:
                pass
    return frame


def identities():
    return (builtins.__import__, socket.socket.connect, socket.socket.connect_ex,
            socket.create_connection, socket.getaddrinfo,
            phobert_checkpoint.load_notebook_checkpoint,
            *(sys.modules.get(name) for name in ("torch", "transformers", "onnxruntime")))


def test_ledger_and_patch_restoration():
    before = identities()
    ledger, lifecycle, comparison, counts = run_recovery_demo()
    assert identities() == before
    assert len(ledger) == 121
    assert ledger.event_id.tolist() == list(range(1, 122))
    assert len(lifecycle) == 12 and len(comparison) == 4 and len(counts) == 8
    assert comparison.same_instance.all() and comparison.scores_equal.all()
    np.testing.assert_allclose(comparison[['score_local', 'score_flash', 'score_pro']],
                               np.tile([.5, .75, .25], (4, 1)))
    assert comparison.tier.tolist() == comparison.fresh_tier.tolist() == [1] * 4
    failures = lifecycle[lifecycle.phase == 'failed'].set_index('scenario')
    assert failures.is_loaded.to_dict() == {'tokenizer': False, 'eval': False,
                                           'session': False, 'inference': True}
    for scenario, group in ledger.groupby('scenario'):
        abandoned = set(group.loc[group.event == 'abandoned', 'resource'])
        assert not abandoned.intersection(group.loc[group.event == 'use', 'resource'])
        initial = group[group.phase == 'initial']
        assert sum(initial.event == 'inference_attempt') == (scenario == 'inference')
        retry = group[(group.phase == 'retry') & (group.owner == 'recovery')]
        assert sum(retry.event == 'created') == (0 if scenario == 'inference' else 2)
    pd.testing.assert_frame_equal(run_recovery_demo()[0], ledger)
    assert identities() == before


def test_patches_restored_when_unexpected_exception_escapes(monkeypatch):
    from src.routers.phobert import PhoBERTRouter
    before = identities()
    def unexpected(*args, **kwargs):
        raise ValueError('unexpected failure')
    monkeypatch.setattr(PhoBERTRouter, 'predict_proba', unexpected)
    with pytest.raises(ValueError, match='unexpected failure'):
        run_recovery_demo()
    assert identities() == before


def test_clean_kernel_rendered_tables():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    # The final assertion cell executes inside the same fresh kernel as Run All.
    nb.cells.append(nbformat.v4.new_code_cell(
        "import builtins, socket, sys\n"
        "assert builtins.__import__.__module__ == 'builtins'\n"
        "assert socket.create_connection.__module__ == 'socket'\n"
        "assert all(sys.modules.get(n) is None or getattr(sys.modules[n], '__file__', None) "
        "for n in ('torch', 'transformers', 'onnxruntime'))\n"))
    executed = NotebookClient(nb, timeout=120, kernel_name='python3',
                              resources={'metadata': {'path': str(ROOT)}}).execute()
    outputs = [out for cell in executed.cells for out in cell.get('outputs', [])]
    assert not any(out.output_type == 'error' for out in outputs)
    tables = [html_table(out.data['text/html'])
              for out in outputs if 'text/html' in out.get('data', {})]
    assert len(tables) == 4
    lifecycle, comparison, counts, ledger = tables
    assert [len(t) for t in tables] == [12, 4, 8, 121]
    assert comparison['review_status'].eq('not_reviewed').all()
    assert comparison['scores_equal'].all() and comparison['same_instance'].all()
    assert ledger['event_id'].tolist() == list(range(1, 122))
    assert (ledger.event == 'retry').sum() == 4
    assert (ledger.outcome == 'load_failure').sum() == 3
    assert (ledger.outcome == 'inference_failure').sum() == 1
    saved = nbformat.read(NOTEBOOK, as_version=4)
    assert all(cell.execution_count is not None for cell in saved.cells if cell.cell_type == 'code')
    saved_html = [out.data['text/html'] for cell in saved.cells
                  for out in cell.get('outputs', []) if 'text/html' in out.get('data', {})]
    assert len(saved_html) == 4
    for saved_table, actual_table in zip(saved_html, tables):
        pd.testing.assert_frame_equal(html_table(saved_table), actual_table)
