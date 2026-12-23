# Portable synthetic bundle notebook

Tutorial: [portable_presentation_bundle_offline.ipynb](../notebooks/portable_presentation_bundle_offline.ipynb).

1. Use the existing repo environment and its `.venv` Jupyter kernel (pandas,
   nbformat, nbclient and ipykernel installed). Open from repo root or `notebooks/`.
2. Select **Restart & Run All**. No model API, network, credential or real artifact
   is needed. Only `create_bundle` literal synthetic content is copied.
3. Inspect three saved HTML tables: inventory of 4 files with full SHA-256 before
   and after relocation, coverage (3 payload files, 5 internal links in 2 Markdown
   documents), and three negative controls (`MISMATCH`, `MISSING`, `FAIL`).
4. The reader uses an explicit new root while cwd is unrelated. Temporary copies
   are cleaned automatically. Review status remains `not_reviewed`; cost/usage
   are unknown, not zero. No random sample is used.
5. Run local regression checks from repo root:

   ```sh
   .venv/bin/python -m pytest tests/test_portable_presentation_bundle_notebook.py tests/test_portable_presentation_bundle_offline.py -q
   git diff --check
   ```

Tests execute a fresh kernel with network/subprocess calls denied inside the
notebook, inspect rendered HTML and saved outputs, and verify negative controls.
The original example tests retain their existing isolated reader CLI check.

Integrity is not authenticity: updating a file and its manifest does not establish
provenance. The manifest has no independent trust anchor. Reader and validators
are supplied by the repo, not the data bundle. This is not a self-contained app,
clean-clone certification, whole-project README acceptance, video or slide deck.
Only the data relocation rehearsal for week08:28,32,36 is covered; full demo
fallback and clean-clone acceptance remain separate.
