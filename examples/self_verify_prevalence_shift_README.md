# AP327 — Self-verify precision under prior shift (offline only)

Run from repository root:

```sh
.venv/bin/python -m examples.self_verify_prevalence_shift_offline
.venv/bin/python -m pytest tests/test_self_verify_prevalence_shift_offline.py
```

The example reuses the real Way B cascade through the fixed-tape fake generator
in [the confusion example](self_verify_confusion_offline.py). Each generated
answer has a separate synthetic oracle entry. Execution never receives that
oracle. Verdicts are **not** correctness labels. No live model or policy change.

## What is held fixed, and what changes?

The 20-case calibration fixture contains ten correct and ten incorrect local
answers. Eight correct answers and two incorrect answers get CÓ, fixing
sensitivity `s=P(accept|correct)=0.8` and false-accept rate
`f=P(accept|incorrect)=0.2`. These are synthetic conditional rates, not measured
properties of a real verifier. With input correctness prevalence `p`:

- Acceptance rate: `a=p*s+(1-p)*f` (denominator: all incoming cases).
- Accepted precision: `p*s/a` (denominator: accepted cases).
- Accepted error rate: `(1-p)*f/a` (denominator: accepted cases).
- Wrong-return risk: `(1-p)*f` (denominator: all incoming cases).
- Escalation rate: `1-a`; expected escalations: `N*(1-a)`.

`transport` reports expected counts; fractional counts are permitted. Independent
finite populations are built directly using a rank-modulo-five tape rule, not
by turning transported metrics back into counts. Pandas post-hoc counting
checks the two paths. With 100 incoming cases per population:

| Input correctness | Accepted | Accepted correct/wrong | Precision | Wrong-return risk | Escalated |
|---|---:|---:|---:|---:|---:|
| 0.20 | 32 | 16 / 16 | 0.500000 | 0.16 | 68 |
| 0.50 | 50 | 40 / 10 | 0.800000 | 0.10 | 50 |
| 0.80 | 68 | 64 / 4 | 0.941176 | 0.04 | 32 |

Thus fixed verifier conditional rates do **not** imply fixed accepted-answer
quality. Accepted error is not the same as wrong-return risk per input.
Escalations count local-to-flash transfers, not total model calls. Flash answers
are deliberately ungraded; no final cascade accuracy or benefit of escalation
is claimed. Usage and cost are unknown (`null`).

## Scope and assumptions

- AP207/AP256 establish confusion-matrix replay/accounting; this task transports
  conditional rates across prevalences and independently checks finite counts,
  rather than duplicating that confusion notebook.
- AP203/AP288 provide oracle controls; this task uses an oracle only for
  post-hoc scoring, never dispatch or a best-possible routing policy.
- Prior shift assumes `P(verdict|correctness)` is invariant as `P(correctness)`
  changes, with fixed local acceptance behavior and complete binary grading.
  **This assumption is unverified on real data.** Changes in answer difficulty,
  source mix within correctness strata, or verifier behavior can invalidate it.
- Unknown correctness/unparseable events raise an error in this controlled
  analysis; they are not treated as incorrect/negative or silently excluded.
  The parent confusion example handles their broader accounting separately.
- Zero denominators produce `null`, including empty populations and precision
  when nothing is accepted. Undefined input conditional rates are rejected,
  not replaced by zero. Boundary prevalence may leave one conditional rate
  unobservable in the finite population even though the transport parameter is
  fixed by the original calibration fixture.

This completes only an offline synthetic sensitivity analysis for week04 Way B;
it does not validate a real verifier, tune thresholds, close validation runs,
or change the three-tier routing definitions.
