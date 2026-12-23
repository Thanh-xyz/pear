"""AP681: fresh-kernel HTML is the evidence, not the JSON marker.

The small literal oracle below describes authored fixtures, not numeric parsing
or a second implementation of the cache guard.
"""
from copy import deepcopy
from html.parser import HTMLParser
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/cache_unicode_signs_offline.ipynb"
ANSWER = "Payload nguyên văn: −2,5 / -2.5"
# case, question, query, stored signature, query signature, guarded result
FIXTURES = [
    ("positive_exact", "Tính 2 + 3", "Tính 2 + 3", "[2, 3]", "[2, 3]", "exact"),
    ("ascii_exact", "Tính -2 + 3", "Tính -2 + 3", "[-2, 3]", "[-2, 3]", "exact"),
    ("unicode_exact", "Tính −2 + 3", "Tính −2 + 3", "[−2, 3]", "[−2, 3]", "exact"),
    ("positive_paraphrase", "Tính 2 + 3", "Hãy tính 2 + 3", "[2, 3]", "[2, 3]", "semantic"),
    ("ascii_paraphrase", "Tính -2 + 3", "Hãy tính -2 + 3", "[-2, 3]", "[-2, 3]", "semantic"),
    ("unicode_paraphrase", "Tính −2 + 3", "Hãy tính −2 + 3", "[−2, 3]", "[−2, 3]", "semantic"),
    ("ascii_to_positive", "Tính -2 + 3", "Tính 2 + 3", "[-2, 3]", "[2, 3]", "miss"),
    ("unicode_to_positive", "Tính −2 + 3", "Tính 2 + 3", "[−2, 3]", "[2, 3]", "miss"),
    ("positive_to_unicode", "Tính 2 + 3", "Tính −2 + 3", "[2, 3]", "[−2, 3]", "miss"),
    ("positive_to_ascii", "Tính 2 + 3", "Tính -2 + 3", "[2, 3]", "[-2, 3]", "miss"),
    ("ascii_to_unicode", "Tính -2 + 3", "Tính −2 + 3", "[-2, 3]", "[−2, 3]", "miss"),
    ("unicode_to_ascii", "Tính −2 + 3", "Tính -2 + 3", "[−2, 3]", "[-2, 3]", "miss"),
    ("attached_changed", "Xét x12 và a_2", "Xét x13 và a_2", "[12, 2]", "[13, 2]", "miss"),
    ("attached_same", "Xét x12 và a_2", "Hãy xét x12 và a_2", "[12, 2]", "[12, 2]", "semantic"),
    ("decimal_comma", "Tính −2,5 + 3", "Hãy tính −2.5 + 3", "[−2.5, 3]", "[−2.5, 3]", "semantic"),
    ("spaced_minus_limit", "Tính 2 + 3", "Tính − 2 + 3", "[2, 3]", "[2, 3]", "semantic"),
    ("en_dash_limit", "Tính 2 + 3", "Tính –2 + 3", "[2, 3]", "[2, 3]", "semantic"),
    ("same_numbers_limit", "Tính 2 + 3", "Tính 2 × 3", "[2, 3]", "[2, 3]", "semantic"),
]


class Tables(HTMLParser):
    """Preserve literal Unicode cell text; ignore pandas' index header cells."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.section = self.tag = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.table = {"columns": [], "rows": []}
        elif tag in ("thead", "tbody"):
            self.section = tag
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.tag, self.text = tag, ""

    def handle_data(self, data):
        if self.tag:
            self.text += data

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            if (self.section == "thead" and self.text.strip()) or tag == "td":
                self.row.append(self.text.strip())
            self.tag = None
        elif tag == "tr":
            if self.section == "thead":
                self.table["columns"] = self.row
            elif self.section == "tbody":
                self.table["rows"].append(self.row)
        elif tag == "table":
            cols = self.table["columns"]
            assert len(cols) == len(set(cols))
            assert all(len(row) == len(cols) for row in self.table["rows"])
            self.tables.append([dict(zip(cols, row)) for row in self.table["rows"]])


def html_tables(nb):
    tables = []
    for cell in nb.cells:
        for output in cell.get("outputs", []):
            html = output.get("data", {}).get("text/html")
            if html:
                tables.extend(Tables(html).tables)
    return tables


def assert_rendered(nb):
    tables = html_tables(nb)
    assert len(tables) == 3
    lookup = next(t for t in tables if t and "stored_signature" in t[0])
    counters = next(t for t in tables if t and "lookups" in t[0])
    assert len(lookup) == 36
    keyed = {(r["guard"], r["case"]): r for r in lookup}
    assert len(keyed) == 36
    assert set(keyed) == {(g, f[0]) for g in ("True", "False") for f in FIXTURES}
    for guard in ("True", "False"):
        for case, question, query, stored_sig, query_sig, guarded_path in FIXTURES:
            row = keyed[guard, case]
            path = guarded_path if guard == "True" or guarded_path == "exact" else "semantic"
            expected = {
                "stored_question": question, "stored_answer": ANSWER, "query": query,
                "stored_signature": stored_sig, "query_signature": query_sig,
                "path": path, "match_type": "None" if path == "miss" else path,
                "attempted_path": "exact" if path == "exact" else "semantic",
                "hit": str(path != "miss"), "rejected_number_mismatch": str(path == "miss"),
                "encoder_calls": "1" if path == "exact" else "2",
                "cosine_or_exact_score": "1.0", "entry_unchanged": "True",
                "review_status": "not_reviewed",
            }
            for col, value in expected.items():
                assert row[col] == value, (guard, case, col, row[col], value)
            # Codepoint annotations must describe the actual question, including
            # spaced U+2212 and en dash; signatures do not imply equivalence.
            for prefix, text in (("stored", question), ("query", query)):
                import unicodedata
                annotation = "; ".join(
                    f"{c} U+{ord(c):04X} {unicodedata.name(c)}"
                    for c in dict.fromkeys(text) if c in "-−–—－+×"
                ) or "none"
                assert row[f"{prefix}_sign_codepoints"] == annotation
        arm = [r for r in lookup if r["guard"] == guard]
        exact = [r for r in arm if r["attempted_path"] == "exact"]
        semantic = [r for r in arm if r["attempted_path"] == "semantic"]
        assert len(exact) == 3 and len(semantic) == 15
        # The identical numeric score has two distinct meanings: exact sentinel
        # (put only) versus measured cosine (put + lookup encoder call).
        assert sum(int(r["encoder_calls"]) for r in arm) == 33
        assert all(r["match_type"] == "exact" for r in exact)
        assert all(r["match_type"] != "exact" for r in semantic)
    assert len(counters) == 2 and {r["guard"] for r in counters} == {"True", "False"}
    for total in counters:
        arm = [r for r in lookup if r["guard"] == total["guard"]]
        hits = sum(r["hit"] == "True" for r in arm)
        misses = sum(r["hit"] == "False" for r in arm)
        rejected = sum(r["rejected_number_mismatch"] == "True" for r in arm)
        assert int(total["lookups"]) == len(arm) == hits + misses == 18
        assert int(total["hits"]) == hits
        assert int(total["misses"]) == misses
        assert int(total["number_mismatch_rejections"]) == rejected <= misses


@pytest.fixture(scope="module")
def executed(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("unicode_kernel")
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    # Relocate only repository discovery so all kernel writes stay in tmp_path.
    original = "ROOT = Path.cwd() if (Path.cwd() / 'src/cache.py').exists() else Path.cwd().parent"
    assert original in nb.cells[1].source
    nb.cells[1].source = nb.cells[1].source.replace(original, f"ROOT = Path({str(ROOT)!r})")
    bootstrap = nbformat.v4.new_code_cell('''
import sys, socket, importlib.abc, os
sys.dont_write_bytecode = True
def denied(*args, **kwargs):
    raise RuntimeError("AP681 forbids network access")
socket.create_connection = denied
socket.socket.connect = denied
socket.socket.connect_ex = denied
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'sentence_transformers', 'transformers', 'huggingface_hub'}:
            raise RuntimeError("AP681 forbids model downloads/imports")
sys.meta_path.insert(0, NoModels())
try:
    socket.create_connection(('example.invalid', 443))
except RuntimeError:
    pass
else:
    raise AssertionError("network guard inactive")
''')
    nb.cells.insert(0, bootstrap)
    env = dict(os.environ)
    for name in ("HOME", "IPYTHONDIR", "JUPYTER_CONFIG_DIR", "JUPYTER_DATA_DIR",
                 "JUPYTER_RUNTIME_DIR", "XDG_CACHE_HOME", "HF_HOME", "MPLCONFIGDIR"):
        env[name] = str(tmp_path / name.lower())
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
    NotebookClient(nb, timeout=120, kernel_name="python3", resources={"metadata": {"path": str(tmp_path)}}).execute(env=env)
    assert not any(o.output_type == "error" for c in nb.cells for o in c.get("outputs", []))
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    return nb


def test_clean_kernel_rendered_tables(executed):
    assert_rendered(executed)


@pytest.mark.parametrize("before,after", [
    ("<td>[−2, 3]</td>", "<td>[-2, 3]</td>"),
    # The middle cell is match_type, not attempted_path or path.
    ("<td>exact</td>\n      <td>exact</td>\n      <td>exact</td>",
     "<td>exact</td>\n      <td>semantic</td>\n      <td>exact</td>"),
    ("<td>11</td>", "<td>12</td>"),
    ("<td>Tính −2 + 3</td>", "<td>Tính -2 + 3</td>"),
    (f"<td>{ANSWER}</td>", "<td>changed answer</td>"),
    ("<td>Tính − 2 + 3</td>", "<td>Tính −2 + 3</td>"),
    ("<td>Tính –2 + 3</td>", "<td>Tính −2 + 3</td>"),
    ("<td>1</td>", "<td>2</td>"),
])
def test_html_mutations_cannot_hide_behind_correct_json(executed, before, after):
    mutated = deepcopy(executed)
    markers_before = [o.get("text", "") for c in executed.cells for o in c.get("outputs", [])]
    changed = False
    for cell in mutated.cells:
        for output in cell.get("outputs", []):
            data = output.get("data", {})
            if not changed and before in data.get("text/html", ""):
                data["text/html"] = data["text/html"].replace(before, after, 1)
                changed = True
    assert changed, before
    assert markers_before == [o.get("text", "") for c in mutated.cells for o in c.get("outputs", [])]
    with pytest.raises(AssertionError):
        assert_rendered(mutated)
