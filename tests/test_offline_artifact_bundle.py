import hashlib
import json
import os
from pathlib import Path

import pytest

from scripts.check_offline_artifact_bundle import main, validate_bundle


def digest(data=b'artifact'):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def bundle(tmp_path):
    (tmp_path / 'table.csv').write_bytes(b'artifact')
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'table.csv': digest()}))
    return tmp_path, manifest


def test_valid_readonly_and_extras(bundle, capsys):
    root, manifest = bundle
    (root / 'extra.html').write_bytes(b'<script>throw 1</script>')
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.iterdir()}
    result = validate_bundle(root, manifest)
    assert result['status'] == 'OK'
    assert result['counts'] == dict(checked=1, missing=0, mismatch=0, invalid=0)
    assert result['unverified'] == [{'path': 'extra.html', 'status': 'unverified'}]
    assert main(['--bundle-root', str(root), '--manifest', str(manifest)]) == 0
    assert json.loads(capsys.readouterr().out)['status'] == 'OK'
    assert before == {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.iterdir()}


@pytest.mark.parametrize('mode,status,count', [('tampered', 'MISMATCH', 'mismatch'), ('missing', 'MISSING', 'missing')])
def test_bad_content(bundle, mode, status, count):
    root, manifest = bundle
    if mode == 'missing':
        (root / 'table.csv').unlink()
    else:
        (root / 'table.csv').write_bytes(b'tampered')
    assert validate_bundle(root, manifest)['status'] == status
    assert validate_bundle(root, manifest)['counts'][count] == 1


@pytest.mark.parametrize('name', ['../outside', '/absolute', 'C:/secret', 'a/../../b',
                                  'a\\b', './table.csv', 'https://host/file',
                                  '.env', '.env.local', '.secrets/key', '.codex/auth.json',
                                  'credentials.json', 'key.pem', 'a//b', ''])
def test_unsafe_paths_never_opened(bundle, monkeypatch, name):
    root, manifest = bundle
    manifest.write_text(json.dumps({name: digest()}))
    original = os.open
    opened = []

    def spy(path, *args, **kwargs):
        opened.append(str(path))
        return original(path, *args, **kwargs)

    monkeypatch.setattr(os, 'open', spy)
    result = validate_bundle(root, manifest)
    assert result['counts']['checked'] == 0
    assert result['counts']['invalid'] == 1
    assert opened == ['/', *root.parts[1:], 'manifest.json']


@pytest.mark.parametrize('payload', ['{"x":"a","x":"b"}', '[]', 'null', '{', '"text"',
                                      '{"x":{"a":1,"a":2}}'])
def test_invalid_manifest(bundle, payload):
    root, manifest = bundle
    manifest.write_text(payload)
    assert validate_bundle(root, manifest)['status'] == 'INVALID_MANIFEST'


@pytest.mark.parametrize('value', ['', 'g' * 64, 'a' * 63, None, 42, {}, []])
def test_digest_validation(bundle, value):
    root, manifest = bundle
    manifest.write_text(json.dumps({'table.csv': value}))
    assert validate_bundle(root, manifest)['counts']['invalid'] == 1


@pytest.mark.parametrize('directory', [False, True])
def test_external_symlink(bundle, tmp_path, directory):
    root, manifest = bundle
    outside = root.parent / (root.name + '-outside')
    outside.mkdir()
    (outside / 'payload').write_bytes(b'artifact')
    if directory:
        (root / 'link').symlink_to(outside, target_is_directory=True)
        name = 'link/payload'
    else:
        (root / 'link').symlink_to(outside / 'payload')
        name = 'link'
    manifest.write_text(json.dumps({name: digest()}))
    before = (outside / 'payload').read_bytes()
    result = validate_bundle(root, manifest)
    assert result['counts']['invalid'] == 1
    assert result['counts']['checked'] == 0
    assert (outside / 'payload').read_bytes() == before


def test_internal_symlink_fifo_and_directory_rejected(bundle):
    root, manifest = bundle
    (root / 'link').symlink_to(root / 'table.csv')
    (root / 'dir').mkdir()
    os.mkfifo(root / 'pipe')
    manifest.write_text(json.dumps({name: digest() for name in ['link', 'dir', 'pipe']}))
    assert validate_bundle(root, manifest)['counts']['invalid'] == 3


def test_secret_manifest_and_external_manifest_not_opened(bundle, monkeypatch):
    root, _ = bundle
    def forbidden(*args, **kwargs):
        pytest.fail('must reject before opening')
    monkeypatch.setattr(os, 'open', forbidden)
    assert validate_bundle(root, root / '.env')['status'] == 'INVALID_MANIFEST'
    assert validate_bundle(root, root.parent / 'manifest.json')['status'] == 'INVALID_MANIFEST'


def test_manifest_symlink(bundle):
    root, manifest = bundle
    (root / 'linked.json').symlink_to(manifest)
    assert validate_bundle(root, root / 'linked.json')['status'] == 'INVALID_MANIFEST'


def test_inventory_does_not_open_secrets(bundle, monkeypatch):
    root, manifest = bundle
    (root / '.secrets').mkdir()
    original = os.open
    def guarded(path, *args, **kwargs):
        assert '.secrets' not in Path(path).parts
        return original(path, *args, **kwargs)
    monkeypatch.setattr(os, 'open', guarded)
    result = validate_bundle(root, manifest)
    assert result['status'] == 'OK'
    assert result['unverified'] == [{'path': '.secrets', 'status': 'excluded_secret_path'}]


def test_uppercase_and_combined_failures(bundle):
    root, manifest = bundle
    manifest.write_text(json.dumps({'table.csv': digest().upper(), 'absent': digest(), '../bad': digest()}))
    result = validate_bundle(root, manifest)
    assert result['counts'] == dict(checked=1, missing=1, mismatch=0, invalid=1)
    assert result['status'] == 'INVALID_BUNDLE'
