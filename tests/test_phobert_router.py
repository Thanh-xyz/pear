"""Offline contract checks for R4 without model weights or optional ML packages."""
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call

import numpy as np
import pytest

from src.routers.base import Router
from src.routers.phobert import PhoBERTRouter, _sigmoid, segment_vietnamese_for_phobert


def test_fresh_import_and_injected_inference_need_no_optional_dependencies():
    script = """
import sys

class RejectOptionalImports:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'pyvi', 'onnxruntime'}:
            raise AssertionError(fullname)

def reject_network(event, args):
    if event in {'socket.connect', 'socket.getaddrinfo'}:
        raise AssertionError(event)

sys.meta_path.insert(0, RejectOptionalImports())
sys.addaudithook(reject_network)
from src.routers.phobert import PhoBERTRouter
router = PhoBERTRouter(word_segment=False, logits_fn=lambda batch: [[0, 0, 0]])
router.predict_proba(['Một câu hỏi'])
"""
    subprocess.run([sys.executable, "-B", "-c", script], cwd=Path(__file__).resolve().parents[1], check=True)


@pytest.mark.parametrize("expression", [
    r"$x^2  + \frac{1}{y}$", r"$$a + b = c$$", r"\(m_1 \leq m_2\)",
    r"\[\sqrt{x + y}\]", r"\frac{a + \sqrt{b}}{c}", r"\begin{align}x &= a + b\end{align}",
    "x^2 + 3x − 4 = 0", "x + y = z", "-1.234,56%", "2.5e-3",
    r"\frac{x}{y}+2x", r"\frac{\sqrt{a^{2} + b^{2}}}{2}", "$x$+2,5", r"\(x\)3,14",
    "x∈ℝ", "3m²", "x² + y²",
])
def test_segmenter_only_receives_prose(expression):
    segmenter = Mock(side_effect=str.upper)
    text = f"Giá trị {expression} bằng bao nhiêu"
    result = segment_vietnamese_for_phobert(text, segmenter=segmenter)
    assert result == f"GIÁ TRỊ {expression} BẰNG BAO NHIÊU"
    assert segmenter.call_args_list == [call("Giá trị"), call("bằng bao nhiêu")]


def test_pyvi_is_optional_and_keeps_formulas_intact(monkeypatch):
    text = "  Học   sinh\nđếm $x  + y$ và  3,14  "
    monkeypatch.setitem(sys.modules, "pyvi", None)
    assert segment_vietnamese_for_phobert(text) == "Học sinh đếm $x  + y$ và 3,14"
    tokenize = Mock(side_effect=lambda span: span.replace("Học sinh", "Học_sinh"))
    monkeypatch.setitem(sys.modules, "pyvi", SimpleNamespace(ViTokenizer=SimpleNamespace(tokenize=tokenize)))
    assert segment_vietnamese_for_phobert(text) == "Học_sinh đếm $x  + y$ và 3,14"
    assert tokenize.call_args_list == [call("Học sinh đếm"), call("và")]


def test_predict_batches_segmented_questions_in_order_and_scales_independent_logits():
    questions = [f"Học sinh lớp {grade}" for grade in range(1, 6)]
    logits = Mock(side_effect=[
        np.array([[0, 2, -2], [-4, 4, 0]]),
        np.zeros((2, 3)),
        np.array([[1e6, -1e6, 0]]),
    ])
    router = PhoBERTRouter(
        logits_fn=logits, batch_size=2, temperature=2.0,
        segmenter=lambda text: text.replace("Học sinh", "Học_sinh"),
    )
    assert router.is_loaded
    with np.errstate(all="raise"):
        scores = router.predict_proba(questions)
    assert logits.call_args_list == [
        call(["Học_sinh lớp 1", "Học_sinh lớp 2"]),
        call(["Học_sinh lớp 3", "Học_sinh lớp 4"]),
        call(["Học_sinh lớp 5"]),
    ]
    assert scores.shape == (5, 3) and scores.dtype.kind == "f"
    assert np.isfinite(scores).all() and ((scores >= 0) & (scores <= 1)).all()
    np.testing.assert_allclose(scores[:2], 1 / (1 + np.exp([[0, -1, 1], [2, -2, 0]])))
    np.testing.assert_array_equal(scores[2:4], np.full((2, 3), 0.5))
    np.testing.assert_array_equal(scores[4], [1, 0, 0.5])


def test_extreme_finite_logits_are_stable_even_with_small_temperature():
    limit = np.finfo(float).max
    logits = np.array([[-limit, 0.0, limit]])
    router = PhoBERTRouter(logits_fn=lambda batch: logits, temperature=0.01, word_segment=False)
    with np.errstate(all="raise"):
        np.testing.assert_array_equal(_sigmoid(logits), [[0, 0.5, 1]])
        np.testing.assert_array_equal(router.predict_proba(["Tính"]), [[0, 0.5, 1]])


def test_route_uses_cheapest_eligible_tier_including_equality_and_falls_back_to_pro():
    questions = ["  Học   sinh ", "Tam giác", "Hàm số", "Đạo hàm"]
    logits = Mock(return_value=np.array([[0, 8, 1], [-1, 0, 5], [-1, -2, 4], [-4, -3, -2]]))
    segmenter = Mock(side_effect=AssertionError("word segmentation disabled"))
    router = PhoBERTRouter(logits_fn=logits, word_segment=False, segmenter=segmenter)
    assert PhoBERTRouter.route is Router.route
    assert router.route(questions, threshold=0.5) == [0, 1, 2, 2]
    logits.assert_called_once_with(questions)
    segmenter.assert_not_called()


@pytest.mark.parametrize(("field", "value"), [
    ("max_length", 7), ("max_length", 8.5), ("max_length", True),
    ("batch_size", 0), ("batch_size", 1.5), ("batch_size", True),
    ("backend", "tf"), ("backend", 123), ("backend", None),
    ("temperature", 0), ("temperature", -1), ("temperature", True), ("temperature", np.bool_(True)),
    ("temperature", np.nan), ("temperature", np.inf), ("temperature", "1.0"),
])
def test_invalid_configuration(field, value):
    with pytest.raises(ValueError, match=field):
        PhoBERTRouter(**{field: value})


@pytest.mark.parametrize("backend", ["pytorch_int8", "onnx"])
def test_cpu_only_backends_reject_non_cpu_device(backend):
    with pytest.raises(ValueError, match="cpu"):
        PhoBERTRouter(backend=backend, device="cuda")


@pytest.mark.parametrize("questions", [[""], ["Câu hỏi", "  "], [None], "Câu hỏi"])
def test_invalid_questions_fail_before_inference(questions):
    router = PhoBERTRouter()
    with pytest.raises(ValueError, match="Questions"):
        router.predict_proba(questions)
    with pytest.raises(ValueError, match="Questions"):
        router.benchmark_latency_ms(questions)


def test_empty_questions_matches_base_router_and_escaped_dollar_preserves_math():
    # R-F05: empty list returns (0, 3) and [] matching Router / LLMRouter, while benchmark requires >=1
    router = PhoBERTRouter()
    empty = router.predict_proba([])
    assert empty.shape == (0, 3)
    assert router.route([], threshold=0.5) == []
    with pytest.raises(ValueError, match="Questions"):
        router.benchmark_latency_ms([])

    # R-F04: escaped \$ must not open a math span and corrupt subsequent $x$
    segmented = segment_vietnamese_for_phobert(r"Giá \$5 và $x$ đúng không?", segmenter=str.upper)
    assert "$x$" in segmented and "$X$" not in segmented


@pytest.mark.parametrize("bad_logits", [
    np.array([[0, 1, np.nan]]), np.array([[np.inf, 0, 0]]), np.array([[0, -np.inf, 0]]),
    np.array([[True, False, True]]), np.array([[0, 1j, 0]]), np.array([["1", "0", "1"]]),
])
def test_rejects_invalid_logits_instead_of_dispatching(bad_logits):
    router = PhoBERTRouter(logits_fn=lambda batch: bad_logits, word_segment=False)
    with pytest.raises(ValueError, match="finite real"):
        router.route(["Câu hỏi"], 0.5)


@pytest.mark.parametrize("shape", [(3,), (1, 2), (1, 4), (2, 3), (1, 1, 3)])
def test_validates_each_batch_shape_including_final_partial_batch(shape):
    logits = Mock(side_effect=[np.zeros((2, 3)), np.zeros(shape)])
    router = PhoBERTRouter(logits_fn=logits, batch_size=2, word_segment=False)
    with pytest.raises(ValueError, match="shape"):
        router.predict_proba(["Một", "Hai", "Ba"])


def test_missing_checkpoint_fails_before_importing_optional_packages(monkeypatch):
    monkeypatch.setitem(sys.modules, "torch", None)
    router = PhoBERTRouter()
    assert not router.is_loaded
    with pytest.raises(RuntimeError, match="Kaggle.*models/phobert_router/"):
        router.predict_proba(["Câu hỏi"])
    missing = PhoBERTRouter(model_dir=Path(__file__).with_suffix(".missing"))
    with pytest.raises(FileNotFoundError, match="checkpoint directory.*missing"):
        missing.predict_proba(["Câu hỏi"])
    assert not missing.is_loaded


def test_local_checkpoint_loaded_once_on_cpu_in_inference_mode(monkeypatch):
    directory = Path(__file__).parent
    torch = MagicMock()
    transformers = MagicMock()
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    tokenizer_loader = transformers.AutoTokenizer.from_pretrained
    model_loader = transformers.AutoModelForSequenceClassification.from_pretrained
    tensor = Mock()
    tensor.cpu.return_value.numpy.return_value = np.array([[1, 2]], dtype=np.int64)
    tokenizer_loader.return_value.return_value = {"input_ids": tensor}
    model = model_loader.return_value
    model.return_value.logits.cpu.return_value.numpy.return_value = np.zeros((1, 3))

    router = PhoBERTRouter(model_dir=directory, max_length=8, batch_size=1, word_segment=False)
    assert not router.is_loaded
    tokenizer_loader.assert_not_called()
    model_loader.assert_not_called()
    for question in ["Một", "Hai"]:
        np.testing.assert_array_equal(router.predict_proba([question]), [[0.5, 0.5, 0.5]])
        tokenizer_loader.return_value.assert_called_with(
            [question], padding=True, truncation=True, max_length=8, return_tensors="pt",
        )
    assert router.is_loaded
    tokenizer_loader.assert_called_once_with(str(directory), local_files_only=True)
    model_loader.assert_called_once_with(str(directory), local_files_only=True)
    model.to.assert_called_once_with("cpu")
    model.eval.assert_called_once_with()
    assert tensor.to.call_args_list == [call("cpu"), call("cpu")]
    assert torch.inference_mode.return_value.__enter__.call_count == 2
    assert model.call_args_list == [call(input_ids=tensor.to.return_value)] * 2


def test_latency_excludes_warmup_and_measures_single_questions_in_milliseconds(monkeypatch):
    clock = Mock(side_effect=[0, 0.001, 0.01, 0.012, 0.1, 0.106])
    monkeypatch.setattr("src.routers.phobert.perf_counter", clock)
    logits = Mock(return_value=np.zeros((1, 3)))
    router = PhoBERTRouter(logits_fn=logits, word_segment=False)
    result = router.benchmark_latency_ms(["Một", "Hai", "Ba"], warmup=2)
    assert logits.call_args_list == [call(["Một"])] * 3 + [call(["Hai"]), call(["Ba"])]
    assert result == {
        "n": 3, "device": "cpu", "backend": "pytorch", "word_segment": False,
        "mean_ms": pytest.approx(3.0), "p50_ms": pytest.approx(2.0), "p95_ms": pytest.approx(5.6),
    }
    for metric in ("mean_ms", "p50_ms", "p95_ms"):
        assert isinstance(result[metric], float) and result[metric] >= 0


def test_pytorch_int8_quantizes_linear_layers_on_cpu_and_benchmarks_backend(monkeypatch):
    directory = Path(__file__).parent
    torch = MagicMock()
    transformers = MagicMock()
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)

    tensor = Mock()
    short_tensor = Mock()
    tensor.cpu.return_value.numpy.return_value = np.array([[1, 2], [3, 4]], dtype=np.int64)
    short_tensor.cpu.return_value.numpy.return_value = np.array([[1, 2]], dtype=np.int64)
    transformers.AutoTokenizer.from_pretrained.return_value.side_effect = [
        {"input_ids": tensor}, {"input_ids": short_tensor},
    ]
    base_model = transformers.AutoModelForSequenceClassification.from_pretrained.return_value
    quantized_model = MagicMock()
    quantized_model.return_value.logits.cpu.return_value.numpy.side_effect = [
        np.array([[0.0, 2.0, -2.0], [1.0, -1.0, 0.0]]),
        np.array([[0.0, 0.0, 0.0]]),
    ]
    quantize_dynamic = torch.ao.quantization.quantize_dynamic
    quantize_dynamic.return_value = quantized_model

    router = PhoBERTRouter(
        model_dir=directory, backend="pytorch_int8", max_length=16, batch_size=2, word_segment=False,
    )
    scores = router.predict_proba(["Một", "Hai"])
    assert scores.shape == (2, 3)
    assert np.isfinite(scores).all() and ((scores >= 0) & (scores <= 1)).all()
    np.testing.assert_allclose(scores[0], _sigmoid(np.array([0.0, 2.0, -2.0])))

    base_model.to.assert_called_once_with("cpu")
    base_model.eval.assert_called_once_with()
    quantize_dynamic.assert_called_once_with(base_model, {torch.nn.Linear}, dtype=torch.qint8)

    bench = router.benchmark_latency_ms(["Một"], warmup=0)
    assert bench["backend"] == "pytorch_int8"
    assert bench["device"] == "cpu"
    assert bench["n"] == 1


def test_onnx_backend_loads_session_without_torch_and_benchmarks_backend(monkeypatch, tmp_path):
    (tmp_path / "model.onnx").write_bytes(b"stub-onnx")
    monkeypatch.setitem(sys.modules, "torch", None)
    ort = MagicMock()
    transformers = MagicMock()
    monkeypatch.setitem(sys.modules, "onnxruntime", ort)
    monkeypatch.setitem(sys.modules, "transformers", transformers)

    tokenizer = transformers.AutoTokenizer.from_pretrained.return_value
    tokenizer.side_effect = [
        {"input_ids": np.array([[1, 2], [3, 4]]), "attention_mask": np.array([[1, 1], [1, 0]])},
        {"input_ids": np.array([[1, 2]]), "attention_mask": np.array([[1, 1]])},
    ]
    session = ort.InferenceSession.return_value
    session.get_inputs.return_value = [SimpleNamespace(name="input_ids", type="tensor(int64)"),
                                       SimpleNamespace(name="attention_mask", type="tensor(int64)")]
    session.run.side_effect = [
        [np.array([[0.0, 2.0, -2.0], [1.0, -1.0, 0.0]])],
        [np.array([[0.0, 0.0, 0.0]])],
    ]

    router = PhoBERTRouter(
        model_dir=tmp_path, backend="onnx", max_length=16, batch_size=2, word_segment=False,
    )
    scores = router.predict_proba(["Một", "Hai"])
    assert router.is_loaded
    assert scores.shape == (2, 3)
    np.testing.assert_allclose(scores, _sigmoid(np.array([[0.0, 2.0, -2.0], [1.0, -1.0, 0.0]])))

    transformers.AutoTokenizer.from_pretrained.assert_called_once_with(str(tmp_path), local_files_only=True)
    ort.InferenceSession.assert_called_once_with(str(tmp_path / "model.onnx"), providers=["CPUExecutionProvider"])

    bench = router.benchmark_latency_ms(["Một"], warmup=0)
    assert bench["backend"] == "onnx"
    assert bench["device"] == "cpu"
    assert bench["n"] == 1


def test_onnx_backend_fail_closed_on_missing_file_or_dependency(monkeypatch, tmp_path):
    router_missing = PhoBERTRouter(model_dir=tmp_path, backend="onnx", word_segment=False)
    with pytest.raises(FileNotFoundError, match="ONNX model file"):
        router_missing.predict_proba(["Một"])

    (tmp_path / "a.onnx").write_bytes(b"a")
    (tmp_path / "b.onnx").write_bytes(b"b")
    router_ambiguous = PhoBERTRouter(model_dir=tmp_path, backend="onnx", word_segment=False)
    with pytest.raises(RuntimeError, match="Multiple .onnx files"):
        router_ambiguous.predict_proba(["Một"])

    (tmp_path / "model.onnx").write_bytes(b"stub")
    monkeypatch.setitem(sys.modules, "onnxruntime", None)
    router_no_ort = PhoBERTRouter(model_dir=tmp_path, backend="onnx", word_segment=False)
    with pytest.raises(RuntimeError, match="onnxruntime"):
        router_no_ort.predict_proba(["Một"])


@pytest.mark.parametrize("warmup", [-1, True, 1.5])
def test_invalid_latency_warmup(warmup):
    with pytest.raises(ValueError, match="warmup"):
        PhoBERTRouter().benchmark_latency_ms(["Câu hỏi"], warmup=warmup)
