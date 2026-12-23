"""AP475: independently check controls, saved Run All, and presentation."""
import json
from pathlib import Path

import nbformat

from notebooks.cache_unicode_signs_view import run_example

ROOT = Path(__file__).resolve().parents[1]


def test_guard_controls_and_counter_reconciliation():
    payload = run_example()
    assert len(payload["rows"]) == 36
    by_case = {(r["guard"], r["case"]): r for r in payload["rows"]}
    for name in ("positive_exact", "ascii_exact", "unicode_exact"):
        assert by_case[True, name]["path"] == "exact"
        assert by_case[True, name]["encoder_calls"] == 1
    for name in ("ascii_to_positive", "unicode_to_positive", "ascii_to_unicode",
                 "unicode_to_ascii", "positive_to_unicode", "positive_to_ascii",
                 "attached_changed"):
        guarded, unguarded = by_case[True, name], by_case[False, name]
        assert not guarded["hit"] and guarded["rejected_number_mismatch"]
        assert unguarded["hit"] and unguarded["path"] == "semantic"
    for name in ("ascii_paraphrase", "unicode_paraphrase", "positive_paraphrase",
                 "decimal_comma", "attached_same", "spaced_minus_limit",
                 "en_dash_limit", "same_numbers_limit"):
        assert by_case[True, name]["path"] == "semantic"
    assert by_case[True, "ascii_to_unicode"]["stored_signature"] == ["-2", "3"]
    assert by_case[True, "ascii_to_unicode"]["query_signature"] == ["−2", "3"]
    assert all(r["entry_unchanged"] and r["review_status"] == "not_reviewed"
               for r in payload["rows"])
    assert payload["counters"] == [
        {"guard": True, "lookups": 18, "hits": 11, "misses": 7, "number_mismatch_rejections": 7},
        {"guard": False, "lookups": 18, "hits": 18, "misses": 0, "number_mismatch_rejections": 0},
    ]


def test_saved_run_all_and_documented_scope():
    nb = nbformat.read(ROOT / "notebooks/cache_unicode_signs_offline.ipynb", as_version=4)
    nbformat.validate(nb)
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    text = "".join(o.get("text", "") for o in outputs)
    line = next(s for s in text.splitlines() if s.startswith("AP475_RESULT_JSON="))
    assert json.loads(line.split("=", 1)[1]) == run_example()
    assert sum("text/html" in o.get("data", {}) for o in outputs) == 3
    prose = "\n".join(c.source for c in nb.cells if c.cell_type == "markdown")
    for term in ("not_reviewed", "100-pair", "not tuned", "not accuracy",
                 "U+002D", "U+2212", "denominator 18", "not a parser"):
        assert term in prose
    assert (ROOT / "examples/cache_unicode_signs_notebook_README.md").exists()
