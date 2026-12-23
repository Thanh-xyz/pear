# Offline notebook checkpoint → CPU

Notebook `PhoBERTMultiLabelRouter` uses AutoModel → CLS first token → dropout
0.2 → Linear(hidden_size, 3), not AutoModelForSequenceClassification.
Create `phobert_checkpoint.json` in the directory supplied as `model_dir`:

```json
{
  "architecture": "PhoBERTMultiLabelRouter",
  "label_order": ["local", "flash", "pro"],
  "checkpoint": "best_fold.pt",
  "backbone_dir": "backbone",
  "tokenizer_dir": "tokenizer"
}
```

Supply the original notebook dictionary (`state_dict`, `model_name`, `fold`,
`smoke_test`), a complete local HF backbone (matching config and weights), and
complete local tokenizer assets. Paths are absolute or relative to this directory.
No missing resource is downloaded. `model_name` is provenance only; all HF calls
use local_files_only=True. Obtain assets through a separately authorized process.
The manifest asserts architecture/order absent from old exports: verify order
against notebook targets. Filenames do not determine architecture. Without this
manifest, the existing HF sequence-classification path is unchanged; invalid
manifests fail rather than fall back.

```python
from src.routers.phobert import PhoBERTRouter
router = PhoBERTRouter(model_dir="/local/export", device="cpu", word_segment=False)
scores = router.predict_proba(["Câu hỏi đã tách từ"])
print(router.checkpoint_metadata)  # populated on lazy load
```

Match training segmentation and max length; this example assumes presegmented
input. Scores are independent sigmoid outputs in local/flash/pro order, not
softmax classes. Strict loading rejects missing/extra keys and shape mismatch.
CPU/eval and router inference mode disable dropout and gradients. PyTorch must
support torch.load(weights_only=True); unsafe pickle fallback is forbidden.
Use trusted artifacts: weights-only deserialization is not a general sandbox.

Metadata retains fold/smoke_test. Smoke exports warn and are diagnostic only,
not production routers or evidence of held-out quality. No notebook change,
training, remote call or 540 MB checkpoint download is part of this work.
Actual checkpoint loading, latency, quality, memory, and quantized parity remain
pending/unknown. Tests with fake backbones do not complete real-model week04
acceptance; numerical tests explicitly skip when real torch is unavailable.
