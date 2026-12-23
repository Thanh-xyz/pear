# AP184 — offline transport exceptions

The supplied chain already catches ordinary factory/generate exceptions for
Analyze, Solve, Verify and Tutor. Pre-edit injected-client probes confirmed
all six Solve/Verify/Tutor boundary cases return safe traces. No production
logic, prompts, public fields, retry budget or successful behavior was changed.

`tests/test_chain_transport_exceptions.py` covers mixed tiers, full/hint modes,
repair attempts, preservation of earlier telemetry, unknown totals after a
missing response, stop-without-resend, and a clean subsequent invocation using
the same factory. It also checks that KeyboardInterrupt/SystemExit propagate.
C0/C1 deliberately retain their existing runner exception contract: they raise
rather than returning a new result shape. These tests freeze that behavior;
this task does not redefine direct-answer configurations.

Run the six test modules named in the AP184 brief. All clients are injected
mocks; default-client and socket access are forbidden by the new test fixture.
These checks are not live model quality or pricing validation.
