"""Root traversal regressions; all file contents are synthetic tmp_path fixtures."""

import hashlib
import json
import os

import pytest

from scripts import check_offline_artifact_bundle as checker


@pytest.fixture
def bundle(tmp_path):
    root = tmp_path / 'parent' / 'bundle'
    root.mkdir(parents=True)
    (root / 'payload').write_bytes(b'synthetic')
    (root / 'manifest.json').write_text(json.dumps({
        'payload': hashlib.sha256(b'synthetic').hexdigest(),
    }))
    return root


@pytest.mark.parametrize('kind', ['root', 'ancestor', 'cancelled_ancestor'])
@pytest.mark.parametrize('relative', [False, True])
def test_symlink_root_rejected_before_content_open(bundle, tmp_path, monkeypatch,
                                                   capsys, kind, relative):
    alias = tmp_path / 'alias'
    target = bundle if kind == 'root' else bundle.parent
    alias.symlink_to(target, target_is_directory=True)
    root = alias if kind == 'root' else alias / 'bundle'
    if kind == 'cancelled_ancestor':
        # abspath would erase the symlink. Traversal must still reject it.
        root = alias / '..' / 'parent' / 'bundle'
    monkeypatch.chdir(tmp_path)
    if relative:
        root = root.relative_to(tmp_path)

    original = os.open
    attempted = []

    def guarded(path, flags, *args, **kwargs):
        attempted.append(str(path))
        assert str(path) not in ('manifest.json', 'payload'), 'content open attempted'
        return original(path, flags, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail('manifest/payload reader must not run after root rejection')

    monkeypatch.setattr(os, 'open', guarded)
    monkeypatch.setattr(checker, '_open_regular', forbidden)
    monkeypatch.setattr(checker.json, 'load', forbidden)
    expected = {
        'status': 'INVALID_MANIFEST',
        'counts': dict(checked=0, missing=0, mismatch=0, invalid=1),
        'entries': [], 'unverified': [],
        'errors': ['manifest_unreadable_or_invalid'],
    }
    assert checker.validate_bundle(root, root / 'manifest.json') == expected
    assert checker.main(['--bundle-root', str(root), '--manifest',
                         str(root / 'manifest.json')]) == 2
    assert json.loads(capsys.readouterr().out) == expected
    assert attempted.count('alias') == 2


@pytest.mark.parametrize('relative', [False, True])
@pytest.mark.parametrize('mode', ['valid', 'missing', 'mismatch', 'invalid'])
def test_normal_root_preserves_counts(bundle, tmp_path, monkeypatch, relative, mode):
    if mode == 'missing':
        (bundle / 'payload').unlink()
    elif mode == 'mismatch':
        (bundle / 'payload').write_bytes(b'changed')
    elif mode == 'invalid':
        (bundle / 'manifest.json').write_text('{"../escape": "invalid"}')
    monkeypatch.chdir(tmp_path)
    root = bundle.relative_to(tmp_path) if relative else bundle
    result = checker.validate_bundle(root, root / 'manifest.json')
    assert result['counts'] == dict(
        checked=int(mode in ('valid', 'mismatch')), missing=int(mode == 'missing'),
        mismatch=int(mode == 'mismatch'), invalid=int(mode == 'invalid'))
    assert result['status'] == {
        'valid': 'OK', 'missing': 'MISSING', 'mismatch': 'MISMATCH',
        'invalid': 'INVALID_BUNDLE',
    }[mode]


@pytest.mark.parametrize('failure', ['none', 'ancestor', 'manifest'])
def test_descriptors_closed_on_success_and_exception(bundle, monkeypatch, failure):
    original_open, original_close, original_dup = os.open, os.close, os.dup
    active = set()

    def tracked_open(path, flags, *args, **kwargs):
        if failure == 'ancestor' and str(path) == 'bundle':
            raise PermissionError('synthetic traversal failure')
        fd = original_open(path, flags, *args, **kwargs)
        active.add(fd)
        return fd

    def tracked_dup(fd):
        duplicate = original_dup(fd)
        active.add(duplicate)
        return duplicate

    def tracked_close(fd):
        original_close(fd)
        active.discard(fd)

    if failure == 'manifest':
        (bundle / 'manifest.json').write_text('{')
    # fdopen closes its own fd at C level; track only directory descriptors.
    def directory_open(path, flags, *args, **kwargs):
        fd = tracked_open(path, flags, *args, **kwargs)
        if not flags & os.O_DIRECTORY:
            active.discard(fd)
        return fd

    monkeypatch.setattr(os, 'open', directory_open)
    monkeypatch.setattr(os, 'close', tracked_close)
    monkeypatch.setattr(os, 'dup', tracked_dup)
    result = checker.validate_bundle(bundle, bundle / 'manifest.json')
    assert result['status'] == ('OK' if failure == 'none' else 'INVALID_MANIFEST')
    assert not active


def test_ancestor_replaced_after_open_stays_descriptor_relative(bundle, monkeypatch):
    original = os.open
    moved = bundle.parent.with_name('moved')

    def replace_after_open(path, flags, *args, **kwargs):
        fd = original(path, flags, *args, **kwargs)
        if str(path) == 'parent':
            bundle.parent.rename(moved)
            bundle.parent.symlink_to(moved, target_is_directory=True)
        return fd

    monkeypatch.setattr(os, 'open', replace_after_open)
    result = checker.validate_bundle(bundle, bundle / 'manifest.json')
    assert result['status'] == 'OK'
    assert result['counts'] == dict(checked=1, missing=0, mismatch=0, invalid=0)
