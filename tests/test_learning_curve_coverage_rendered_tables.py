"""AP652: check reader-visible HTML, independently of AP565_EVIDENCE.

Pandas deliberately truncates long cells. Compare the *visible projection* of
the harness manifests, not hidden JSON or byte-identical images. Full group IDs
and full panel digests cannot be certified by these truncated HTML cells.
"""
from copy import deepcopy
from html.parser import HTMLParser
import re
import sys
from pathlib import Path

import nbformat
import pandas as pd
import pytest
from nbclient import NotebookClient

from examples.learning_curve_source_coverage_offline import SOURCES, run_example


ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "notebooks/learning_curve_source_coverage_offline.ipynb"


class TableParser(HTMLParser):
    """Read cell text, ignoring CSS, whitespace, and the pandas index column."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("th", "td"):
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row[1:])
            self.row = None


def parse_table(html):
    parser = TableParser()
    parser.feed(html)
    assert parser.rows, "HTML table has no visible rows"
    columns, *rows = parser.rows
    assert len(columns) == len(set(columns)), "duplicate visible columns"
    assert all(len(row) == len(columns) for row in rows), "incomplete visible row"
    return columns, rows


def html_outputs(notebook):
    return [output for cell in notebook.cells if cell.cell_type == "code"
            for output in cell.outputs if "text/html" in output.get("data", {})]


def rendered_tables(notebook):
    outputs = html_outputs(notebook)
    assert len(outputs) == 3, "expected budgets, panels and coverage HTML tables"
    tables = {}
    for output in outputs:
        columns, rows = parse_table(output.data["text/html"])
        name = ("budgets" if "synthetic_accuracy" in columns else
                "panels" if "evaluation_input_sha256" in columns else "coverage")
        assert name not in tables, "duplicate rendered table"
        tables[name] = (columns, rows)
    assert set(tables) == {"budgets", "panels", "coverage"}
    return tables


def expected_frames(report):
    """Project actual fit membership; do not resample or implement a classifier."""
    budgets, panels, coverage = [], [], []
    evaluation = pd.DataFrame(report["fixture"]["evaluation"])
    for branch, result in report["branches"].items():
        previous_sources = set()
        for manifest in result["manifests"]:
            members = pd.DataFrame(manifest["members"])
            sources = set(members.source)
            budgets.append({
                "branch": branch, "requested_budget_pct": 100 * manifest["fraction"],
                "available_train_rows": result["available_train_rows"],
                "available_train_groups": result["available_train_groups"],
                "n_train_rows": len(members),
                "n_train_groups": members.group_id.nunique(),
                "train_group_ids": sorted(set(members.group_id)),
                "train_sources": sorted(sources),
                "new_sources": sorted(sources - previous_sources),
                "synthetic_accuracy": manifest["accuracy"],
            })
            assert manifest["evaluation_ids"] == evaluation.id.tolist()
            assert manifest["evaluation_input_sha256"] == report["evaluation_input_sha256"]
            panels.append({
                "branch": branch, "requested_budget_pct": 100 * manifest["fraction"],
                "n_eval_rows": len(evaluation),
                "evaluation_input_sha256": report["evaluation_input_sha256"],
            })
            for source in SOURCES:
                selected = members.loc[members.source.eq(source)]
                mask = evaluation.source.eq(source)
                correct = sum(pred == label for pred, label in zip(
                    pd.Series(manifest["predictions"])[mask], evaluation.loc[mask, "label"],
                    strict=True))
                coverage.append({
                    "branch": branch, "fraction": manifest["fraction"], "source": source,
                    "n_train_rows": len(selected),
                    "n_train_groups": selected.group_id.nunique(),
                    "source_seen": bool(len(selected)),
                    "n_eval_rows": int(mask.sum()),
                    "n_eval_groups": evaluation.loc[mask].group_id.nunique(),
                    "n_eval_correct": correct, "eval_accuracy": correct / int(mask.sum()),
                    "evaluation_present": bool(mask.any()),
                })
            previous_sources = sources
    return {"budgets": pd.DataFrame(budgets), "panels": pd.DataFrame(panels),
            "coverage": pd.DataFrame(coverage)}


def assert_visible_contract(notebook, expected):
    actual = rendered_tables(notebook)
    # The same pandas display projection handles six-decimal precision and
    # ellipsis, but expected values come exclusively from the harness manifests.
    for name, frame in expected.items():
        columns, rows = actual[name]
        expected_columns, expected_rows = parse_table(frame._repr_html_())
        assert columns == expected_columns, f"{name}: visible columns differ"
        assert sorted(rows) == sorted(expected_rows), f"{name}: visible cells differ"
    return actual


@pytest.fixture(scope="module")
def witness(tmp_path_factory):
    work = tmp_path_factory.mktemp("ap652-kernel")
    # Only a temporary directory is written. This symlink lets the unchanged
    # notebook locate its harness while its kernel runs outside the repository.
    (work / "examples").symlink_to(ROOT / "examples", target_is_directory=True)
    saved = nbformat.read(PATH, as_version=4)
    nbformat.validate(saved)
    fresh = deepcopy(saved)
    for cell in fresh.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    fresh.cells.insert(0, nbformat.v4.new_code_cell(
        f"import sys\nsys.path.insert(0, {str(ROOT)!r})\n"
        "import socket\n"
        "def _deny_network(*args, **kwargs):\n"
        "    raise AssertionError('AP652 kernel must stay offline')\n"
        "socket.socket.connect = _deny_network\n"
        "socket.socket.connect_ex = _deny_network\n"
        "socket.create_connection = _deny_network\n"
        "socket.getaddrinfo = _deny_network\n"
        "try:\n"
        "    socket.create_connection(('example.invalid', 443))\n"
        "except AssertionError:\n"
        "    pass\n"
        "else:\n"
        "    raise AssertionError('network guard is inactive')\n"))
    # Use the repo interpreter explicitly, not the host's default kernelspec.
    client = NotebookClient(fresh, timeout=180, kernel_name="python3",
                            resources={"metadata": {"path": str(work)}})
    from jupyter_client import KernelManager
    manager = KernelManager(kernel_name="python3")
    manager.kernel_spec.argv = [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"]
    client.km = manager
    client.execute()
    for notebook in (saved, fresh):
        codes = [c for c in notebook.cells if c.cell_type == "code"]
        assert all(c.execution_count is not None for c in codes)
        assert not any(o.output_type == "error" for c in codes for o in c.outputs)
        assert notebook.metadata.synthetic_only is True
        assert notebook.metadata.review_status == "not_reviewed"
    return saved, fresh, expected_frames(run_example())


@pytest.mark.parametrize("version", [0, 1], ids=["saved", "fresh"])
def test_rendered_cells_against_membership(witness, version):
    saved, fresh, expected = witness
    actual = assert_visible_contract((saved, fresh)[version], expected)
    assert len(actual["budgets"][1]) == len(actual["panels"][1]) == 8
    assert len(actual["coverage"][1]) == 24


def test_saved_and_fresh_visible_semantic_parity(witness):
    saved, fresh, _ = witness
    assert rendered_tables(saved) == rendered_tables(fresh)
    markdown = "\n".join(c.source for c in saved.cells if c.cell_type == "markdown")
    assert "No real AUC/APGR" in markdown
    assert "never AUC or APGR" in markdown
    assert "not_reviewed" in markdown


@pytest.mark.parametrize("version", [0, 1], ids=["saved", "fresh"])
@pytest.mark.parametrize("mutation", ["drop_zero_source", "change_groups", "change_panel_hash"])
def test_visible_corruption_rejected_with_evidence_intact(witness, version, mutation):
    saved, fresh, expected = witness
    original = (saved, fresh)[version]
    damaged = deepcopy(original)
    outputs = html_outputs(damaged)
    index = 1 if mutation == "change_panel_hash" else 2
    html = outputs[index].data["text/html"]
    rows = list(re.finditer(r"<tr>.*?</tr>", html, flags=re.S))
    # Row 1 is synthetic-B at the smallest budget: explicitly zero train,
    # nonzero evaluation. Mutate only display HTML, never stream/evidence.
    row = rows[0] if mutation == "change_panel_hash" else rows[1]
    segment = row.group()
    if mutation == "drop_zero_source":
        assert "synthetic-B" in segment and "<td>0</td>" in segment
        replacement = ""
    else:
        cells = list(re.finditer(r"<td>(.*?)</td>", segment, flags=re.S))
        column = 3 if mutation == "change_panel_hash" else 4
        cell = cells[column]
        value = ("f" if cell.group(1)[0] != "f" else "e") + cell.group(1)[1:] if mutation == "change_panel_hash" else "999"
        replacement = segment[:cell.start(1)] + value + segment[cell.end(1):]
    outputs[index].data["text/html"] = html[:row.start()] + replacement + html[row.end():]
    original_streams = [o for c in original.cells for o in c.get("outputs", [])
                        if o.output_type == "stream"]
    damaged_streams = [o for c in damaged.cells for o in c.get("outputs", [])
                       if o.output_type == "stream"]
    assert original_streams == damaged_streams
    assert any("AP565_EVIDENCE=" in o.text for o in original_streams)
    with pytest.raises(AssertionError, match="visible cells differ"):
        assert_visible_contract(damaged, expected)
