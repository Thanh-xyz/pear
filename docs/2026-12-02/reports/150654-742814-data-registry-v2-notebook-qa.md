# DATA-REGISTRY-V2 — notebook and final QA

- Run: 150654-742814-data-registry-v2-notebook-qa; task DATA-REGISTRY-V2/week01
- Status: IN_PROGRESS

NativeV2 đã verify;đang tạo Notebook12 và chạy clean kernel.

The separate local release is150506-226498-data-registry-v2,2,995 rows,MATH900/VG1000/VM900/VNH195,native verification PASS. V1 remains immutable. No human/independent certification or model calls. Details/evidence will be recorded in this audit directory.

## Interrupted startup

External Jupyter kernel startup was interrupted (exit130) before a successful notebook result was saved. This is not a RunAll PASS. V2 remained unchanged. See execution-failure.json in the audit directory. Recovery uses a clean Python process and an in-process IPython kernel.
