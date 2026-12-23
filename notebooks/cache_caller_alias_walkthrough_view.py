"""AP710: deterministic caller-only interventions using production SemanticCache."""
from contextlib import ExitStack
from dataclasses import FrozenInstanceError
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.cache import SemanticCache


def payload(entry):
    return dict(answer=entry.answer, tier=entry.tier, metadata=entry.metadata,
                embedding=entry.embedding.tolist())


def run_demo():
    """No encoder, no network; all get calls enter the lookup ledger."""
    def deny(*args, **kwargs):
        raise AssertionError("AP710 is offline")

    with ExitStack() as stack:
        for target in ("socket.socket.connect", "socket.socket.connect_ex",
                       "socket.create_connection", "urllib.request.urlopen"):
            stack.enter_context(patch(target, side_effect=deny))
        return _run()


def _run():
    ledger, matrix, counters, controls = [], [], [], []
    fixtures = dict(seed=710, target=[1., 0.], control=[0., 1.],
                    metadata={"nested": {"items": ["synthetic-original"], "tag": "original"}},
                    review_status="not_reviewed")
    cases = [("input", "metadata_dict"), ("input", "metadata_list"),
             ("input", "embedding_write")]
    cases += [(source, action) for source in ("put", "exact", "semantic")
              for action in ("metadata_dict", "metadata_list", "embedding_write",
                             "embedding_writeable", "answer", "tier")]

    def lookup(cache, case, phase, subject, mode):
        text = f"{subject} 7" if mode == "exact" else f"synthetic probe {subject} 7"
        vec = fixtures[subject]
        result = cache.get(text, embedding=vec)
        assert result.hit and result.match_type == mode
        ledger.append(dict(case=case, phase=phase, subject=subject, mode=mode,
                           hit=result.hit, payload=payload(result.entry)))
        return result.entry

    for source, action in cases:
        case = f"{source}:{action}"
        cache = SemanticCache()  # Never override operational threshold/guards.
        metadata = {"nested": {"items": ["synthetic-original"], "tag": "original"}}
        vector = np.array(fixtures["target"])
        entry = cache.put("target 7", "synthetic-original", "local",
                          embedding=vector, metadata=metadata)
        cache.put("control 7", "synthetic-control", "flash",
                  embedding=fixtures["control"], metadata={"untouched": True})
        before = {(subject, mode): payload(lookup(cache, case, "before", subject, mode))
                  for subject in ("target", "control") for mode in ("exact", "semantic")}
        if source in ("exact", "semantic"):
            entry = lookup(cache, case, "acquire_alias", "target", source)
        if action.startswith("metadata"):
            external = metadata if source == "input" else entry.metadata
        elif action.startswith("embedding"):
            external = vector if source == "input" else entry.embedding
        else:
            external = entry
        external_before = (json.dumps(external, sort_keys=True) if isinstance(external, dict)
                           else str(external.tolist()) if isinstance(external, np.ndarray)
                           else str(getattr(external, action)))
        error = None
        try:
            if action == "metadata_dict":
                external["nested"]["tag"] = "caller-edited"
            elif action == "metadata_list":
                external["nested"]["items"].append("caller-edited")
            elif action == "embedding_write":
                external[:] = [0., 1.]
            elif action == "embedding_writeable":
                external.setflags(write=True)
            else:
                setattr(external, action, "caller-edited" if action == "answer" else "pro")
        except (FrozenInstanceError, ValueError) as exc:
            error = type(exc).__name__
        external_after = (json.dumps(external, sort_keys=True) if isinstance(external, dict)
                          else str(external.tolist()) if isinstance(external, np.ndarray)
                          else str(getattr(external, action)))
        expected_rejection = source != "input" and action not in ("metadata_dict", "metadata_list")
        assert (error is not None) == expected_rejection
        assert (external_before == external_after) == expected_rejection
        after = {(subject, mode): payload(lookup(cache, case, "after", subject, mode))
                 for subject in ("target", "control") for mode in ("exact", "semantic")}
        assert before == after
        matrix.append(dict(case=case, alias_source=source, intervention=action,
                           outcome="rejected" if error else "detached_copy_only", error=error,
                           external_before=external_before, external_after=external_after,
                           before=before["target", "exact"],
                           after_exact=after["target", "exact"],
                           after_semantic=after["target", "semantic"], control_unchanged=True,
                           review_status="not_reviewed"))
        controls.append(dict(case=case, before=before["control", "exact"],
                             after_exact=after["control", "exact"],
                             after_semantic=after["control", "semantic"]))
        rows = [r for r in ledger if r["case"] == case]
        assert len(rows) == cache.hits + cache.misses
        counters.append(dict(case=case, ledger_lookups=len(rows), hits=cache.hits,
                             misses=cache.misses, entries=len(cache)))

    # Positive sensitivity control, separate from caller-mutation experiments.
    cache = SemanticCache()
    cache.put("target 7", "synthetic-original", "local", embedding=fixtures["target"])
    old = {m: payload(lookup(cache, "valid_put_control", "before", "target", m))
           for m in ("exact", "semantic")}
    cache.put("target 7", "synthetic-replaced", "pro", embedding=fixtures["target"],
              metadata={"valid_put": True})
    new = {m: payload(lookup(cache, "valid_put_control", "after", "target", m))
           for m in ("exact", "semantic")}
    assert all(new[m]["answer"] == "synthetic-replaced" and new[m]["tier"] == "pro"
               and new[m] != old[m] for m in new)
    counters.append(dict(case="valid_put_control", ledger_lookups=4, hits=cache.hits,
                         misses=cache.misses, entries=len(cache)))
    assert sum(r["ledger_lookups"] for r in counters) == len(ledger)
    return dict(fixtures=fixtures, fixture_sha256=sha256(json.dumps(fixtures, sort_keys=True).encode()).hexdigest(),
                source_sha256=sha256((Path(__file__).resolve().parents[1] / "src/cache.py").read_bytes()).hexdigest(),
                threshold=cache.threshold, matrix=matrix, controls=controls, ledger=ledger,
                counters=counters, positive_control=dict(before=old, after=new))


def tables(evidence):
    """Explicit JSON payloads keep nested metadata visible in HTML, not truncated reprs."""
    def frame(rows):
        return pd.DataFrame([{k: json.dumps(v, sort_keys=True) if isinstance(v, dict) else v
                              for k, v in row.items()} for row in rows])
    return frame(evidence["matrix"]), frame(evidence["controls"]), frame(evidence["counters"])
