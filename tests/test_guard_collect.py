"""Offline integration checks with the two local immutable plans."""
import json
import sys
from pathlib import Path
import shutil
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import guard_collect as guard


OLD = Path('data/responses/resumable-labels-v1')
HELDOUT = Path('data/responses/resumable-labels-heldout-v1')


@pytest.fixture
def dispatch(monkeypatch):
    mock = Mock(return_value=0)
    monkeypatch.setattr(guard, '_dispatch', mock)
    return mock


def test_old_refused_even_via_alias(tmp_path, dispatch):
    alias = tmp_path / 'alias'
    alias.symlink_to(OLD.resolve())
    with pytest.raises(PermissionError, match='collection_refused_export_only'):
        guard.main(['run', '--job', str(alias)])
    dispatch.assert_not_called()


def test_duplicate_job_refused(dispatch):
    with pytest.raises(SystemExit) as err:
        guard.main(['run', '--job', str(HELDOUT), '--job', str(OLD)])
    assert err.value.code == 2
    dispatch.assert_not_called()


def test_heldout_forwarded(dispatch):
    assert guard.main(['run', '--job', str(HELDOUT), '--max-ids', '8']) == 0
    dispatch.assert_called_once_with(['run', f'--job={HELDOUT.resolve()}', '--max-ids=8'])


def test_export_copy(tmp_path, monkeypatch, capsys, dispatch):
    import src.collection_ledger as ledger

    job = tmp_path / OLD.name
    job.mkdir()
    for name in ('plan.json', 'slots.json', 'ledger.sqlite'):
        shutil.copyfile(OLD / name, job / name)
    shutil.copytree(OLD / 'runtime', job / 'runtime')
    registry = tmp_path / 'registry.json'
    data = json.loads(Path(ledger.DEFAULT_REGISTRY).read_text())
    key = json.loads((job / 'plan.json').read_text())['job_key']
    data['jobs'][key]['job_dir'] = str(job)
    registry.write_text(json.dumps(data))
    original = ledger.Ledger
    monkeypatch.setattr(ledger, 'Ledger', lambda path: original(path, registry_path=registry))
    with pytest.raises(PermissionError, match='export_only'):
        guard.main(['run', '--job', str(job)])
    assert guard.main(['export', '--job', str(job)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['assigned_rows'] == 724
    assert result['unknown_rows'] == 2271
    assert Path(result['snapshot']).is_relative_to(job)
    dispatch.assert_not_called()
