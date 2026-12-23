import base64
import json
from pathlib import Path

import pytest

from examples.route_class_mix_control_offline import run_example

PATH = Path(__file__).resolve().parents[1] / "notebooks/route_class_mix_control.ipynb"


def load_outputs():
    notebook = json.loads(PATH.read_text())
    code = [c for c in notebook["cells"] if c["cell_type"] == "code"]
    assert all(c["execution_count"] is not None for c in code)
    outputs = [o for c in code for o in c["outputs"]]
    assert not any(o["output_type"] == "error" for o in outputs)
    return outputs


def test_saved_numerics_not_just_cells():
    outputs = load_outputs()
    text = "".join("".join(o.get("text", [])) for o in outputs)
    line = next(x for x in text.splitlines() if x.startswith("AP458_RESULT_JSON="))
    saved = json.loads(line.split("=", 1)[1])
    assert saved == run_example()
    p = saved["populations"]
    assert p["A"]["pooled_solvable_rates"]["exact"] == pytest.approx(.71)
    assert p["B"]["pooled_solvable_rates"]["exact"] == pytest.approx(.41)
    assert p["A"]["standardized_solvable_rates"] == p["B"]["standardized_solvable_rates"]
    assert p["B_changed"]["standardized_solvable_rates"]["exact"] == pytest.approx(16/30)
    assert p["absent_label2"]["standardized_solvable_rates"]["exact"] is None


def test_rendered_tables_and_figure():
    outputs = load_outputs()
    html = [o["data"]["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    assert len(html) >= 12
    images = [o["data"]["image/png"] for o in outputs if "image/png" in o.get("data", {})]
    assert len(images) == 1
    png = base64.b64decode("".join(images[0]))
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and len(png) > 10000
