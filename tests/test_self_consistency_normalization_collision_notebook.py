from pathlib import Path
from collections import Counter
from copy import deepcopy
import json
import re
import sys

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples.self_consistency_normalization_collision_offline import run_example, tables

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks/self_consistency_normalization_collision_offline.ipynb"


def test_notebook_imports_shared_harness_and_documents_limits():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    source = "\n".join(cell.source for cell in nb.cells)
    assert "from examples.self_consistency_normalization_collision_offline import" in source
    assert "def content_key" not in source and "def lossy_key" not in source
    for text in ("synthetic", "not_reviewed", "AP516", "class B", "denominator", "not a general"):
        assert text in source


def test_saved_run_outputs_match_fixture():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in code)
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    text = "\n".join(o.get("text", "") + o.get("data", {}).get("text/plain", "") for o in outputs)
    assert run_example()["fixture_sha256"] in text
    for ident in ("negative", "fraction", "solution-set", "whitespace", "genuine-wrong"):
        assert ident in text
    assert "3 / 5 cases" in text


# Install after the kernel's local ZMQ transport exists, before notebook imports.
# This is a Python socket guard for this trusted offline notebook, not an OS sandbox.
_CAPTURE_SETUP = '''
import socket
def _deny_network(*args, **kwargs):
    raise RuntimeError("AP590 outbound network forbidden")
socket.socket.connect = _deny_network
socket.socket.connect_ex = _deny_network
socket.create_connection = _deny_network
socket.getaddrinfo = _deny_network
try:
    socket.create_connection(("203.0.113.1", 443))
except RuntimeError as exc:
    assert str(exc) == "AP590 outbound network forbidden"
else:
    raise AssertionError("network guard inactive")
import IPython.display as _ipdisplay
import pandas as _pd
import json as _json
_displayed_frames = []
_original_display = _ipdisplay.display
def _capture_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, _pd.DataFrame):
            # Snapshot the actual argument at call time, not the frames global.
            _displayed_frames.append(_json.loads(obj.to_json(orient="split")))
    return _original_display(*objects, **kwargs)
_ipdisplay.display = _capture_display
'''
_CAPTURE_PREFIX = "AP590_DISPLAY_FRAMES="


def _execute_in_clean_kernel(nb):
    # An explicit executable prevents a system kernelspec selecting another env.
    from jupyter_client import KernelManager

    km = KernelManager(kernel_name="python3")
    km.kernel_spec.argv = [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"]
    client = NotebookClient(nb, km=km, timeout=120, allow_errors=False,
                            resources={"metadata": {"path": str(NOTEBOOK.parents[1])}})
    try:
        # External managers set owns_km=False: explicitly opt into nbclient's
        # finally-based shutdown, channel stop and connection-resource cleanup.
        client.execute(cleanup_kc=True)
    finally:
        assert not km.is_alive(), "clean-kernel execution leaked a live kernel"
        assert client.kc is None, "clean-kernel execution retained client channels"


@pytest.fixture(scope="module")
def clean_display_run():
    before = NOTEBOOK.read_bytes()
    nb = nbformat.reads(before.decode(), as_version=4)
    # Never rely on stored outputs or execution counts.
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell(_CAPTURE_SETUP))
    nb.cells.append(nbformat.v4.new_code_cell(
        f'print({_CAPTURE_PREFIX!r} + _json.dumps(_displayed_frames))'))
    _execute_in_clean_kernel(nb)
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in code)
    assert not any(o.output_type == "error" for c in code for o in c.outputs)
    text = "\n".join(o.get("text", "") for c in code for o in c.outputs)
    payloads = [line[len(_CAPTURE_PREFIX):] for line in text.splitlines()
                if line.startswith(_CAPTURE_PREFIX)]
    assert len(payloads) == 1
    captured = [pd.DataFrame(**item) for item in json.loads(payloads[0])]
    assert NOTEBOOK.read_bytes() == before, "execution must not rewrite the notebook"
    return captured, text


@pytest.mark.parametrize("failure", ["RuntimeError", "AssertionError"])
def test_clean_kernel_cleanup_on_execution_failure(monkeypatch, failure):
    import jupyter_client
    from nbclient.exceptions import CellExecutionError

    managers = []
    manager_type = jupyter_client.KernelManager

    def record_manager(*args, **kwargs):
        manager = manager_type(*args, **kwargs)
        managers.append(manager)
        return manager

    monkeypatch.setattr(jupyter_client, "KernelManager", record_manager)
    nb = nbformat.v4.new_notebook(cells=[
        nbformat.v4.new_code_cell(_CAPTURE_SETUP),
        nbformat.v4.new_code_cell(f'raise {failure}("AP590 cleanup regression")'),
    ])
    with pytest.raises(CellExecutionError, match="AP590 cleanup regression"):
        _execute_in_clean_kernel(nb)
    manager, = managers
    assert not manager.is_alive()
    assert not manager.has_kernel
    assert not Path(manager.connection_file).exists()


def _validate_display(captured):
    """Compare display arguments with harness AND finite raw-response oracle."""
    assert len(captured) == 4
    paired, collisions, decisions, votes = captured
    expected = tables(run_example())
    for actual, name, keys in (
        (paired, "paired", ["id"]),
        (collisions, "collisions", ["id", "mode", "key"]),
        (decisions, "decisions", ["id", "mode"]),
        (votes, "votes", ["id", "vote_id", "mode"]),
    ):
        assert not actual.duplicated(keys).any(), name
        pd.testing.assert_frame_equal(
            actual.sort_values(keys).reset_index(drop=True),
            expected[name][actual.columns].sort_values(keys).reset_index(drop=True),
            check_dtype=False,
        )
        assert list(actual.columns) == {
            "paired": list(expected["paired"].columns),
            "collisions": list(expected["collisions"].columns),
            "decisions": ["id", "mode", "decision", "winning_key", "genuine_agreement",
                          "collision_in_winner", "reference_match", "review_status"],
            "votes": ["id", "mode", "vote_id", "raw_response", "content_key",
                      "normalization_key", "reference", "k", "min_votes",
                      "review_status", "provenance"],
        }[name]

    assert (len(paired), len(collisions), len(decisions), len(votes)) == (5, 3, 10, 30)
    assert votes.groupby(["id", "vote_id"]).ngroups == 15
    assert set(votes["mode"]) == {"preserving", "lossy"}
    assert set(votes.review_status) == set(decisions.review_status) == {"not_reviewed"}
    for _, replay in votes.groupby(["id", "vote_id"]):
        assert len(replay) == 2 and set(replay["mode"]) == {"preserving", "lossy"}
        assert replay.raw_response.nunique() == replay.reference.nunique() == 1

    # Independent finite-fixture oracle: do not call either harness normalizer or
    # majority helper, so changing displayed keys/decisions together still fails.
    oracle_collisions = []
    oracle_decisions = {}
    for (ident, mode), group in votes.groupby(["id", "mode"]):
        group = group.sort_values("vote_id")
        assert list(group.vote_id) == ["1", "2", "3"]
        assert set(group.k) == {3} and set(group.min_votes) == {2}
        contents = [raw.strip() for raw in group.raw_response]
        keys = contents if mode == "preserving" else [re.sub(r"[^0-9]", "", s) for s in contents]
        assert list(group.content_key) == contents
        assert list(group.normalization_key) == keys
        counts = Counter(keys)
        winners = [key for key, count in counts.items() if count >= 2]
        assert len(winners) <= 1
        winner = winners[0] if winners else None
        members = [content for content, key in zip(contents, keys) if key == winner]
        collision = len(set(members)) > 1
        genuine = bool(winners) and not collision
        row, = decisions[(decisions.id == ident) & (decisions["mode"] == mode)].to_dict("records")
        oracle_decisions[ident, mode] = "accept" if winners else "escalate"
        assert row["decision"] == oracle_decisions[ident, mode]
        assert row["winning_key"] == winner
        assert row["collision_in_winner"] == collision
        assert row["genuine_agreement"] == genuine
        if genuine:
            assert row["reference_match"] == (members[0] == group.reference.iloc[0].strip())
        else:
            assert pd.isna(row["reference_match"])
        paired_row = paired[paired.id == ident].iloc[0]
        assert paired_row[f"max_votes_{mode}"] == max(counts.values())
        assert paired_row[f"decision_{mode}"] == oracle_decisions[ident, mode]
        for key in counts:
            positions = [i for i, value in enumerate(keys) if value == key]
            contents_in_group = [contents[i] for i in positions]
            if len(set(contents_in_group)) > 1:
                oracle_collisions.append({
                    "id": ident, "mode": mode, "key": key,
                    "votes_in_group": len(positions),
                    "distinct_content_keys": len(set(contents_in_group)),
                    "vote_ids": [str(i + 1) for i in positions], "members": contents_in_group,
                })
    assert sorted(collisions.to_dict("records"), key=lambda r: r["id"]) == sorted(
        oracle_collisions, key=lambda r: r["id"])
    for row in paired.to_dict("records"):
        assert row["decision_changed"] == (
            oracle_decisions[row["id"], "preserving"] != oracle_decisions[row["id"], "lossy"])
    assert int(paired.decision_changed.sum()) == 3
    assert set(collisions.id) == {"negative", "fraction", "solution-set"}
    wrong = decisions[decisions.id == "genuine-wrong"]
    assert wrong.genuine_agreement.all() and not wrong.collision_in_winner.any()
    assert not wrong.reference_match.any()


def test_clean_kernel_display_matches_harness_and_raw_responses(clean_display_run):
    captured, text = clean_display_run
    assert run_example()["fixture_sha256"] in text and "3 / 5 cases" in text
    _validate_display(captured)


@pytest.mark.parametrize("table,column,value", [
    (3, "normalization_key", "tampered-key"),
    (2, "decision", "tampered-decision"),
    (0, "max_votes_lossy", 99),
    (1, "votes_in_group", 99),
])
def test_display_tampering_fails_despite_unchanged_hash_and_marker(
        clean_display_run, table, column, value):
    captured, text = clean_display_run
    tampered = deepcopy(captured)
    tampered[table].loc[tampered[table].index[0], column] = value
    assert run_example()["fixture_sha256"] in text and "3 / 5 cases" in text
    with pytest.raises(AssertionError):
        _validate_display(tampered)
