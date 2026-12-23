# AP371 — finite float64 embedding ingestion (offline)

`eval.feature_ablation._embedding_rows` validates both the original real numeric
vector and its independent float64 copy. A finite longdouble outside float64's
range now raises an ID-specific `ValueError`, before the manual scaler, classifier
or evaluator runs. Expected cast overflow warnings are locally suppressed; the
result is explicitly checked, never clipped or rescaled.

Run the synthetic regression suite:

```bash
.venv/bin/python -m pytest tests/test_feature_embedding_float64_boundary.py tests/test_feature_ablation.py tests/test_feature_embedding_coordinates_offline.py tests/test_feature_row_alignment_offline.py
```

The boundary tests cover both signs and both train/evaluation membership, with
fit/evaluator spies and strict NumPy overflow handling. Only the four longdouble
overflow cases may skip, with an explicit reason if the platform has no wider
longdouble range. Seven non-skipped valid-input cases cover float32, float64,
signed/unsigned integers, representable longdouble, subnormals and signed zero.
They check all three variants' finite float64 matrices, ID order, embedding
dimension and unchanged caller inputs. These are numerical ingestion controls,
not evidence of feature utility or overall week07 completion. No actual held-out
data, gold/split policy, classifier or regularization changes are involved.
