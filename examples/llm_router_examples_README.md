# R5 few-shot provenance audit (offline)

`eval.llm_router_examples.validate_examples(records, examples, snapshot=metadata)`
accepts explicit iterables of mappings. It performs no file reads, downloads,
model calls or prompt changes, including at import time. Supply records from
the complete intended snapshot, not a prefiltered selection: a subset cannot
establish uniqueness in the complete snapshot.

```python
import json
from eval.llm_router_examples import validate_examples
from src.routers.llm_router import FEW_SHOT_EXAMPLES

# Caller loads/authorizes its own input and checks the digest of the exact bytes.
# records = ...  # mappings with string id, question, split
# metadata = {"snapshot_id": "release/version", "sha256": "<64 hex chars>",
#             "path": "caller input path", "manifest_sha256": "<optional>"}
# report = validate_examples(records, FEW_SHOT_EXAMPLES, snapshot=metadata)
# print(json.dumps(report, ensure_ascii=False, indent=2))
```

Required provenance is a nonblank `snapshot_id` and a 64-hex `sha256` of
the snapshot bytes. Optional `path` and `manifest_sha256` are copied as caller
trace, not independently authenticated. Other metadata fields are ignored.
The validator cannot verify an original file digest from deserialized records;
`snapshot_digest_verified` remains false. The caller must bind records to its
hashed input. Supplying arbitrary metadata is not proof of release membership.

PASS means exactly six distinct nonblank string IDs, each found exactly once
in the supplied records, exact `split == "train"`, exact question equality,
integer difficulties 1–5 (not bool) and bands 2 easy / 2 medium / 2 hard.
There is no trimming, case folding, Unicode normalization or LaTeX rewriting.
Each example report includes ID, split, UTF-8 SHA-256 of both question strings,
match count and equality result; findings identify concrete failures. Reports
do not include raw questions, gold, answers or solutions. The validator does
not build a prompt. The existing renderer selects question/difficulty/reason
only; extra gold fields are tested not to affect its output.

PASS is **not** certification of mathematical correctness, appropriateness of
difficulty labels, source translation quality, or router effectiveness. No
accuracy, latency, usage or cost benchmark is performed.

## Current real examples: not verified

AP054 inspected only the declared release manifest and existing router source;
it did not open the real train/val/test records or gold. Therefore exact real
snapshot membership and question equality remain **unverified**. A module
comment and six balanced ratings are not provenance evidence. Synthetic tests
prove the checking contract only. No existing example, prompt, parser,
difficulty, dataset or pinned file was changed. If a later authorized audit
finds a mismatch, retain its ID/hashes/findings for review rather than replacing
the example automatically.

Run the offline regression tests:

```sh
.venv/bin/python -m pytest tests/test_llm_router_examples.py tests/test_llm_router.py
.venv/bin/python -m py_compile eval/llm_router_examples.py
git diff --check
```
