# AP220 — checkpoint failure recovery (offline)

Run from the repository root:

```bash
.venv/bin/python -m pytest tests/test_chain_checkpoint_fault_injection.py tests/test_run_chains.py -q
```

The regression lives in `tests/test_chain_checkpoint_fault_injection.py`. It uses
`tmp_path`, two validation IDs and two configurations (four `(split,id,config)`
pairs). A fake `_run_one` records every attempted pair; an explicitly injected
factory rejects client construction. The execution identity, selected scope,
factory and implementation stay identical across interruption and resume.
No default client, model API, held-out test run or runtime pin change is needed.

## Faults exercised inside the actual batch/write loop

| Fault | Expected recovery |
| --- | --- |
| `KeyboardInterrupt` immediately after forwarding the first real `flush()` | First pair visible in a separate read; no next pair executed. Resume executes only the other three pairs. |
| `OSError` before the first or second record write | Same exception escapes the runner. Already written pairs are skipped; generated but unwritten pair executes again. |
| `OSError` after forwarding the first or second record flush | Same exception escapes, even though the complete record is already visible. Resume reconciles bytes and does not re-execute that pair. |
| Second write emits and flushes half of its serialized JSON, then raises | First record bytes remain intact. Two subsequent resumes reject the cut tail before any generation, without changing checkpoint or manifest bytes. |

The file wrapper is scoped to the exact checkpoint path and append mode using
`monkeypatch.context()`. Manifest creation, manifest fsync, checkpoint reads and
all other files use real unwrapped handles. Normal context cleanup closes the
wrapped stream without suppressing faults. For valid partial checkpoints, tests
check ordered records, invocation counts by the full triple, unchanged saved byte
prefix and unchanged manifest, then a fully completed no-op resume. The cut tail
is created by the injected write itself, not by editing a completed checkpoint.

## Distinct from AP018 fingerprint drift

AP018-style manifest tests verify that changed inputs, prompts, code, client
identity or settings cannot adopt an existing checkpoint. These AP220 tests keep
the manifest identity fixed and instead verify failure recovery after execution
has already begun. They supplement, rather than replace, existing drift,
newline, corrupt-checkpoint and bounded-resume tests in `tests/test_run_chains.py`.

## Limits

These are deterministic in-process faults, including a real `KeyboardInterrupt`
and real writes through the runner, not a SIGKILL/subprocess or power-loss test.
Checkpoint `flush()` visibility and byte preservation are **not** durability or
checkpoint `fsync()` guarantees. A flush failure can leave a full record visible;
the tests deliberately cover that ambiguity. Single-writer operation is assumed;
no concurrent writer or filesystem-wide failure is simulated. Refusing a cut tail
does not repair it: preserve evidence and obtain a separate reviewed recovery
decision. Production code is unchanged. The real hard-question run required by
week05 remains open; passing these offline cases does not close that live work.
