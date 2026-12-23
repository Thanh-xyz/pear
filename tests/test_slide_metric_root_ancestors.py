"""Root traversal regressions using only synthetic pytest-managed fixtures."""

import hashlib
import json
import os

import pytest

from scripts import check_slide_metric_provenance as checker


CSV = b'model,accuracy,unit,evidence_kind\ntoy,2.345,fraction,synthetic\n'


@pytest.fixture
def bundle(tmp_path):
    root = tmp_path / 'parent' / 'bundle'
    root.mkdir(parents=True)
    (root / 'metrics.csv').write_bytes(CSV)
    (root / 'manifest.json').write_text(json.dumps({
        'version': 1, 'slide_ids': ['S01', 'S02'], 'claims': [{
            'claim_id': 'fixture', 'slide_id': 'S01', 'metric': 'accuracy',
            'unit': 'fraction', 'row': {'model': 'toy'}, 'source': 'metrics.csv',
            'display_value': '2.34', 'rounding': {'mode': 'half_even', 'decimals': 2},
            'evidence_kind': 'synthetic',
        }],
    }))
    return root


def assert_root_failure(result):
    assert result == {
        'status': 'FAIL', 'official_verification': 'not_performed',
        'coverage_basis': 'declared_slide_ids_only_not_prose_audit',
        'checks': [], 'findings': [{'code': 'unreadable_or_invalid_manifest'}],
        'uncovered_slide_ids': [],
    }


@pytest.mark.parametrize('kind', ['root', 'ancestor', 'cancelled_ancestor'])
@pytest.mark.parametrize('relative', [False, True])
def test_symlink_rejected_before_content(bundle, tmp_path, monkeypatch, capsys,
                                         kind, relative):
    alias = tmp_path / 'alias'
    alias.symlink_to(bundle if kind == 'root' else bundle.parent,
                     target_is_directory=True)
    root = alias if kind == 'root' else alias / 'bundle'
    if kind == 'cancelled_ancestor':
        root = alias / '..' / 'parent' / 'bundle'
    monkeypatch.chdir(tmp_path)
    if relative:
        root = root.relative_to(tmp_path)

    def forbidden(*args, **kwargs):
        pytest.fail('content opener must not run after root rejection')

    monkeypatch.setattr(checker, '_open', forbidden)
    assert_root_failure(checker.validate_manifest(root, 'manifest.json'))
    assert checker.main(['--root', str(root), '--manifest', 'manifest.json']) == 1
    assert_root_failure(json.loads(capsys.readouterr().out))


@pytest.mark.parametrize('relative', [False, True])
def test_real_root_preserves_result(bundle, tmp_path, monkeypatch, relative):
    monkeypatch.chdir(tmp_path)
    root = bundle.relative_to(tmp_path) if relative else bundle
    result = checker.validate_manifest(root, 'manifest.json')
    assert result['status'] == 'WARN'
    assert result['official_verification'] == 'not_performed'
    assert result['uncovered_slide_ids'] == ['S02']
    check, = result['checks']
    assert check['status'] == 'PASS'
    assert check['source_sha256'] == hashlib.sha256(CSV).hexdigest()
    assert check['source_record'] == 2
    assert check['source_value'] == '2.345'
    assert check['expected_display'] == '2.34'
    assert check['source_evidence_kind'] == check['evidence_kind'] == 'synthetic'


@pytest.mark.parametrize('failure', ['none', 'ancestor', 'manifest', 'source',
                                      'missing', 'not_directory'])
def test_directory_descriptors_closed(bundle, monkeypatch, failure):
    original_open, original_close, original_dup = os.open, os.close, os.dup
    active = set()

    def tracked_open(path, flags, *args, **kwargs):
        if failure == 'ancestor' and str(path) == 'bundle':
            raise PermissionError('private filesystem error must not escape')
        fd = original_open(path, flags, *args, **kwargs)
        # fdopen owns regular descriptors and closes them at C level.
        if flags & os.O_DIRECTORY:
            active.add(fd)
        return fd

    def tracked_close(fd):
        original_close(fd)
        active.discard(fd)

    def tracked_dup(fd):
        duplicate = original_dup(fd)
        active.add(duplicate)
        return duplicate

    root = bundle
    if failure == 'manifest':
        (bundle / 'manifest.json').write_text('{')
    elif failure == 'source':
        (bundle / 'metrics.csv').unlink()
    elif failure == 'missing':
        root = bundle / 'missing'
    elif failure == 'not_directory':
        root = bundle / 'metrics.csv' / 'child'
    monkeypatch.setattr(os, 'open', tracked_open)
    monkeypatch.setattr(os, 'close', tracked_close)
    monkeypatch.setattr(os, 'dup', tracked_dup)
    result = checker.validate_manifest(root, 'manifest.json')
    assert result['status'] == ('WARN' if failure == 'none' else 'FAIL')
    assert not active
    if failure in {'ancestor', 'missing', 'not_directory'}:
        assert_root_failure(result)


def test_opened_ancestor_remains_pinned(bundle, monkeypatch):
    original = os.open
    moved = bundle.parent.with_name('moved')

    def replace_after_open(path, flags, *args, **kwargs):
        fd = original(path, flags, *args, **kwargs)
        if str(path) == 'parent':
            bundle.parent.rename(moved)
            bundle.parent.symlink_to(moved, target_is_directory=True)
        return fd

    monkeypatch.setattr(os, 'open', replace_after_open)
    result = checker.validate_manifest(bundle, 'manifest.json')
    assert result['status'] == 'WARN'
    assert result['checks'][0]['source_sha256'] == hashlib.sha256(CSV).hexdigest()
