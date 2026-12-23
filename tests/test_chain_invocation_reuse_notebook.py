"""AP715: actual saved HTML and clean-kernel output versus real runner ledger."""
from copy import deepcopy
from hashlib import sha256
from html import unescape
from pathlib import Path
import re
from xml.etree import ElementTree

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks.chain_invocation_reuse_view import build_view, reconcile, run_example, FIELDS

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/chain_invocation_reuse_offline.ipynb"


@pytest.fixture(scope="module")
def payload():
    return run_example()


@pytest.fixture(scope="module", params=[False, True], ids=["saved", "clean-kernel"])
def notebook(request):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    if request.param:
        nb = NotebookClient(nb, timeout=180, resources={"metadata": {"path": str(ROOT)}}).execute()
    assert all(c.execution_count is not None for c in nb.cells if c.cell_type == "code")
    assert not any(o.output_type == "error" for c in nb.cells for o in c.get("outputs", []))
    return nb


def read_table(html):
    table = ElementTree.fromstring(html)
    columns = [c.text for c in table.findall("./thead/tr/th")]
    return [dict(zip(columns, ["".join(c.itertext()) for c in row.findall("td")]))
            for row in table.findall("./tbody/tr")]


def test_saved_and_clean_html_reconcile(notebook, payload):
    data = [o.get("data", {}) for c in notebook.cells for o in c.get("outputs", [])]
    expected = build_view(payload)
    for name in ("ledger", "summary", "checks", "negatives"):
        output = next(d for d in data if d.get("application/json", {}).get("kind") == "AP715_" + name)
        records = expected[name].to_dict("records")
        assert output["application/json"]["records"] == records
        assert read_table(output["text/html"]) == [
            {k: str(v) for k, v in row.items()} for row in records]
    prompts_html = next(d["text/html"] for d in data if "<details>" in d.get("text/html", ""))
    shown = [unescape(s) for s in re.findall(r"<pre>(.*?)</pre>", prompts_html, re.S)]
    calls = [c for r in payload["runs"] for c in r["calls"]]
    assert len(shown) == len(calls) == 264
    assert shown == [c["prompt"] for c in calls]
    assert expected["ledger"]["prompt_sha256"].tolist() == [sha256(s.encode()).hexdigest() for s in shown]
    provenance = next(d["application/json"] for d in data
                      if d.get("application/json", {}).get("kind") == "AP715_provenance")
    for key in ("fixture_sha256", "fixture_source_sha256", "chain_sha256", "seed", "synthetic", "review_status"):
        assert provenance[key] == payload[key]


def test_invocation_oracle_and_unknown_zero(payload):
    meters = dict(known=(7, 3, 1, .125, .5), unknown=(None,) * 5,
                  zero=(0, 0, 0, 0., 0.), mixed=(0, 0, None, None, 0.))
    assert len(payload["checks"]) == len(payload["negatives"]) == 16
    assert all(all(v for k, v in row.items() if k != "pair") for row in payload["checks"])
    for a, b, fresh in zip(payload["runs"][::3], payload["runs"][1::3], payload["runs"][2::3]):
        assert all(reconcile(b, fresh).values())
        result = b["result"]
        assert result["total_calls"] == 6 and result["verify_loops"] == 2
        assert result["verify_passed"] is True and result["tutor_mode"] == "full"
        assert [t["step"] for t in result["traces"]] == ["analyze", "solve", "verify", "solve", "verify", "tutor"]
        assert all(c["tier"] == "local" for c in b["calls"])
        for key, val in zip(FIELDS, meters[b["pair"].split("/")[1]]):
            assert result[key] == (None if val is None else val * 6)
            assert all(t[key] == val for t in result["traces"])
        assert a["result"]["total_calls"] != 0
        if a["pair"].startswith("hint_to_full"):
            assert a["result"]["tutor_mode"] == "hint"
            assert "Chế độ hiện tại: hint" in a["calls"][-1]["prompt"]
            assert "Chế độ hiện tại: full" in b["calls"][-1]["prompt"]


@pytest.mark.parametrize("mutation", ["prompt", "tier", "telemetry"])
def test_oracle_detects_independent_mutations(payload, mutation):
    b, fresh = deepcopy(payload["runs"][1:3])
    if mutation == "prompt":
        b["calls"][0]["prompt"] += " AP119_A_INJECTED"
    elif mutation == "tier":
        b["calls"][0]["tier"] = "flash"
    else:
        b["result"]["cost_usd"] = 999
    assert not all(reconcile(b, fresh).values())


def test_escaping_and_network_guards(payload):
    from notebooks.chain_invocation_reuse_view import forbidden
    with pytest.raises(AssertionError, match="forbidden"):
        forbidden()
    changed = deepcopy(payload)
    changed["runs"][0]["calls"][0]["prompt"] = '<script>alert("x")</script>'
    html = build_view(changed)["prompts_html"]
    assert "<script>" not in html and "&lt;script&gt;" in html
