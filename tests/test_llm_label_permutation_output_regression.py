"""AP645: reconcile actual displays against a locked, independent synthetic oracle."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/llm_fewshot_label_permutation_offline.ipynb"
MIME = "application/vnd.ap645+json"
ARMS = ("baseline", "identity", "permuted")
LABELS = (1, 2, 3, 3, 4, 5)
DONORS = (6, 5, 1, 2, 3, 4)
# Deliberately not imported from the harness or constructed with make_conditions.
EXAMPLES = (
    ("vigsm8k-train-6270", "Có 9 xe đạp và 16 ô tô trong nhà để xe. Tổng số bánh xe trong nhà để xe là bao nhiêu?", "Chỉ cần nhân số xe với số bánh mỗi loại rồi cộng lại."),
    ("math-algebra-1056", "Rút gọn $2a(2a^2 + a) - a^2$.", "Cần áp dụng tính phân phối rồi thu gọn các hạng tử đồng dạng."),
    ("math-algebra-1192", "Phương trình bậc hai $x^2-3x+9=x+41$ có hai nghiệm. Hiệu dương giữa hai nghiệm là bao nhiêu?", "Phải đưa phương trình về dạng chuẩn rồi xác định khoảng cách giữa hai nghiệm."),
    ("math-algebra-1051", "Lisa có 10 người bạn và 34 viên bi. Cô ấy cần thêm ít nhất bao nhiêu viên để mỗi bạn nhận ít nhất một viên và không hai bạn nào nhận cùng số bi?", "Cần tìm tổng nhỏ nhất của mười số nguyên dương khác nhau rồi so với số bi hiện có."),
    ("math-counting_and_probability-265", "Có bao nhiêu cách xếp các chữ số của $45,\\!520$ thành một số có 5 chữ số? (Lưu ý số không thể bắt đầu bằng 0.)", "Phải xử lý đồng thời chữ số lặp và điều kiện loại các hoán vị bắt đầu bằng 0."),
    ("math-intermediate_algebra-335", "Cho $x$ và $y$ là các số thực dương sao cho\n\\[\\frac{1}{x + 2} + \\frac{1}{y + 2} = \\frac{1}{3}.\\]Tìm giá trị nhỏ nhất của $x + 2y.$", "Cần biến đổi ràng buộc phân thức, chứng minh cận dưới và kiểm tra điều kiện đạt dấu bằng."),
)
PROBES = ("within-tier", "cross-tier", "parse", "client", "stable")
UNKNOWN = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")

BOOTSTRAP = r'''
import sys, socket
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
def forbidden(*args, **kwargs):
    raise AssertionError('AP645 network/default model client forbidden')
for name in ('connect', 'connect_ex'):
    setattr(socket.socket, name, forbidden)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname'):
    setattr(socket, name, forbidden)
from src.routers import llm_router
llm_router._default_client_factory = forbidden
assert 'examples.llm_fewshot_label_permutation_offline' not in sys.modules
import IPython.display as display_module
import pandas as pd
original_display = display_module.display
def capture_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, pd.DataFrame):
            original_display({'application/vnd.ap645+json': {
                'kind': 'table', 'split': obj.to_json(orient='split'),
                'index_name': obj.index.name, 'columns_name': obj.columns.name
            }}, raw=True)
    return original_display(*objects, **kwargs)
display_module.display = capture_display
from examples import llm_fewshot_label_permutation_offline as harness
original_generate = harness.ScheduledClient.generate
def capture_generate(self, prompt):
    response = original_generate(self, prompt)
    original_display({'application/vnd.ap645+json': {
        'kind': 'call', 'call': self.ledger[-1]
    }}, raw=True)
    return response
harness.ScheduledClient.generate = capture_generate
original_route = llm_router.LLMRouter.route_with_telemetry
def capture_route(self, *args, **kwargs):
    routed = original_route(self, *args, **kwargs)
    original_display({'application/vnd.ap645+json': {
        'kind': 'telemetry', 'rows': routed[1]
    }}, raw=True)
    return routed
llm_router.LLMRouter.route_with_telemetry = capture_route
'''


@pytest.fixture(scope="module")
def captured():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(BOOTSTRAP))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3",
                       resources={"metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original, "notebook bytes changed"
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in code)
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("text/html" in o.get("data", {}) for o in outputs) == 8
    return [o["data"][MIME] for o in outputs if MIME in o.get("data", {})]


def _table(entry):
    split = json.loads(entry["split"])
    return [dict(zip(split["columns"], row, strict=True)) for row in split["data"]]


def _oracle(arm):
    values = (2, 4, 5, None, 5) if arm == "permuted" else (1, 3, None, None, 5)
    return [dict(condition=arm, id="AP540-probe-" + name, difficulty=d,
                 tier=2 if d is None or d >= 4 else (1 if d == 3 else 0),
                 parse_error=name == "parse" and arm != "permuted",
                 error="client_error" if name == "client" else None,
                 fallback=d is None)
            for name, d in zip(PROBES, values, strict=True)]


def _reconcile(entries):
    tables = [e for e in entries if e["kind"] == "table"]
    assert len(tables) == 8
    meta, positions, counts, histogram, observations, pairs, summary, hashes = map(_table, tables)
    metadata = dict(zip(json.loads(tables[0]["split"])["index"], [r["value"] for r in meta]))
    assert metadata["review_status"] == "not_reviewed"
    assert metadata["synthetic_only"] is True and metadata["random_sampling"] is False
    assert metadata["rng_seed"] is None and metadata["seed"] == 563
    assert len(positions) == 6
    for i, (row, source, donor) in enumerate(zip(positions, EXAMPLES, DONORS, strict=True), 1):
        assert row == dict(condition="permuted", position=i, donor_position=donor,
                           id_before=source[0], id_after=source[0],
                           question_before=source[1], question_after=source[1],
                           rationale_before=source[2], rationale_after=source[2],
                           difficulty_before=LABELS[i - 1], difficulty_after=LABELS[donor - 1])
        assert row["difficulty_before"] != row["difficulty_after"]
    assert counts == [dict(condition=a, example_denominator=6,
                           changed_assignments=6 if a == "permuted" else 0) for a in ARMS]
    hs = json.loads(tables[3]["split"])
    assert hs["index"] == list(ARMS) and hs["columns"] == list(range(1, 6))
    assert tables[3]["columns_name"] == "difficulty (1–5); counts / 6 examples"
    assert hs["data"] == [[Counter(LABELS)[d] for d in range(1, 6)]] * 3
    expected_obs = [r for arm in ARMS for r in _oracle(arm)]
    assert observations == expected_obs
    baseline = {r["id"]: r for r in _oracle("baseline")}
    expected_pairs, expected_summary = [], []
    for arm in ARMS[1:]:
        arm_pairs = []
        for current in _oracle(arm):
            base = baseline[current["id"]]
            comparable = base["difficulty"] is not None and current["difficulty"] is not None
            pair = dict(condition=arm, id=current["id"], difficulty_comparable=comparable)
            for field in ("difficulty", "tier", "fallback"):
                pair["baseline_" + field] = base[field]
                pair[field] = current[field]
                pair[field + "_changed"] = (base[field] != current[field]
                                             if field != "difficulty" or comparable else None)
            for field in ("parse_error", "error"):
                pair["baseline_" + field], pair[field] = base[field], current[field]
            arm_pairs.append(pair)
        expected_pairs.extend(arm_pairs)
        expected_summary.append(dict(condition=arm, pair_denominator=len(arm_pairs),
                                     difficulty_comparable_pairs=sum(p["difficulty_comparable"] for p in arm_pairs),
                                     tier_changed_pairs=sum(p["tier_changed"] for p in arm_pairs),
                                     fallback_changed_pairs=sum(p["fallback_changed"] for p in arm_pairs)))
    assert pairs == expected_pairs and len(pairs) == 10
    assert summary == expected_summary
    assert [r["pair_denominator"] for r in summary] == [5, 5]
    assert [r["difficulty_comparable_pairs"] for r in summary] == [3, 3]
    telemetry = [e["rows"] for e in entries if e["kind"] == "telemetry"]
    assert len(telemetry) == 3 and all(len(rows) == 5 for rows in telemetry)
    for rows in telemetry:
        for row in rows:
            assert all(row[k] is None for k in UNKNOWN)
    calls = [e["call"] for e in entries if e["kind"] == "call"]
    assert len(calls) == len(hashes) == 15
    by_key = {}
    for call, shown, obs in zip(calls, hashes, expected_obs, strict=True):
        assert (call["condition"], call["id"]) == (obs["condition"], obs["id"])
        assert shown == {k: call[k] for k in ("condition", "id", "prompt_sha256")}
        assert shown["prompt_sha256"] == sha256(call["prompt"].encode()).hexdigest()
        assert all(call["response"][k] is None for k in UNKNOWN)
        blocks = call["prompt"].split("\n\n")
        assert len(blocks) == 8
        labels = [LABELS[d - 1] for d in DONORS] if call["condition"] == "permuted" else LABELS
        for block, source, label in zip(blocks[1:-1], EXAMPLES, labels, strict=True):
            question, payload = block.rsplit("\n", 1)
            assert question == "Ví dụ: " + source[1]
            assert json.loads(payload) == dict(difficulty=label, reason=source[2])
        probe = call["id"].removeprefix("AP540-probe-")
        assert blocks[-1] == "Đề bài cần đánh giá:\nSynthetic AP540 probe: " + probe + "."
        by_key[call["condition"], call["id"]] = call["prompt"]
    for query in baseline:
        a, b, c = (by_key[arm, query] for arm in ARMS)
        assert a == b and a != c
        assert a.split("\n\n")[0] == c.split("\n\n")[0]


def test_actual_clean_kernel_displays(captured):
    _reconcile(captured)


@pytest.mark.parametrize("table,column", [(3, 1), (1, "donor_position"), (6, "pair_denominator")])
def test_corrupted_display_is_detected(captured, table, column):
    corrupted = deepcopy(captured)
    entry = [e for e in corrupted if e["kind"] == "table"][table]
    split = json.loads(entry["split"])
    split["data"][0][split["columns"].index(column)] += 1
    entry["split"] = json.dumps(split)
    with pytest.raises(AssertionError):
        _reconcile(corrupted)
