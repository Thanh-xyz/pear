"""Synthetic tmp_path fixtures only; no renderer, repository scan, or live API."""

import json
import os
import shutil

import pytest

from scripts import offline_preview_provenance as p


@pytest.fixture
def package(tmp_path):
    for name, content in [('source.md', b'# synthetic'), ('preview.html', b'<h1>synthetic</h1>'),
                          ('figure.png', b'synthetic asset')]:
        (tmp_path / name).write_bytes(content)
    return tmp_path


def create(root, sidecar='preview.json'):
    return p.create_sidecar(root, sidecar, sources=['source.md'],
                            outputs=['preview.html'], assets=['figure.png'])


def test_deterministic_and_relocated(package, tmp_path):
    create(package)
    create(package, 'second.json')
    assert (package / 'preview.json').read_bytes() == (package / 'second.json').read_bytes()
    moved = tmp_path / 'relocated'
    moved.mkdir()
    for name in ('source.md', 'preview.html', 'figure.png', 'preview.json'):
        shutil.move(package / name, moved / name)
    before = {f.name: f.read_bytes() for f in moved.iterdir()}
    result = p.check_sidecar(moved, 'preview.json')
    assert result['status'] == 'CURRENT'
    assert result['checked'] == 3
    assert result['certification'] == 'not_performed'
    assert before == {f.name: f.read_bytes() for f in moved.iterdir()}


@pytest.mark.parametrize('name', ['source.md', 'preview.html', 'figure.png'])
def test_one_byte_change(package, name):
    create(package)
    original = (package / name).read_bytes()
    (package / name).write_bytes(bytes([original[0] ^ 1]) + original[1:])
    result = p.check_sidecar(package, 'preview.json')
    assert result['status'] == 'STALE'
    assert [e['path'] for e in result['entries'] if e['status'] == 'mismatch'] == [name]


@pytest.mark.parametrize('name', ['../outside', '/etc/passwd', 'https://host/file',
                                  'file:source.md', 'C:/file', 'a\\b', './a', 'a//b',
                                  '.env', '.env.local', '.ssh/id_rsa', 'credentials.json',
                                  'folder/APIKEY.txt', 'auth.json', 'token.json', 'x.key',
                                  '', 'a\x00b'])
def test_reject_paths_before_read(package, name, monkeypatch):
    def forbidden(*args):
        pytest.fail('must not open dependencies before validating declarations')
    monkeypatch.setattr(p, '_digest', forbidden)
    with pytest.raises(ValueError):
        p.build_sidecar(package, sources=[name], outputs=['preview.html'])


@pytest.mark.parametrize('kind', ['file_link', 'directory_link', 'fifo', 'directory', 'missing'])
def test_unsafe_or_missing_dependencies(package, kind):
    create(package)
    (package / 'source.md').unlink()
    if kind == 'file_link':
        (package / 'source.md').symlink_to(package.parent / 'outside.md')
    elif kind == 'directory_link':
        (package / 'source.md').symlink_to(package.parent, target_is_directory=True)
    elif kind == 'fifo':
        os.mkfifo(package / 'source.md')
    elif kind == 'directory':
        (package / 'source.md').mkdir()
    assert p.check_sidecar(package, 'preview.json')['status'] == 'STALE'
    with pytest.raises((OSError, ValueError)):
        create(package, 'new.json')


def test_intermediate_and_root_symlinks(package):
    (package / 'alias').symlink_to(package, target_is_directory=True)
    with pytest.raises(OSError):
        p.build_sidecar(package, sources=['alias/source.md'], outputs=['preview.html'])
    with pytest.raises(OSError):
        p.build_sidecar(package / 'alias', sources=['source.md'], outputs=['preview.html'])


def test_never_overwrite(package):
    before = (package / 'source.md').read_bytes()
    with pytest.raises(ValueError):
        create(package, 'source.md')
    with pytest.raises(ValueError):
        create(package, 'figure.png')
    (package / 'existing.json').write_bytes(b'existing')
    with pytest.raises(FileExistsError):
        create(package, 'existing.json')
    assert (package / 'existing.json').read_bytes() == b'existing'
    create(package)
    original = (package / 'preview.json').read_bytes()
    with pytest.raises(FileExistsError):
        create(package)
    assert (package / 'source.md').read_bytes() == before
    assert (package / 'preview.json').read_bytes() == original


@pytest.mark.parametrize('mutation', ['version', 'digest', 'duplicate', 'empty', 'role',
                                      'self', 'unsafe', 'extra'])
def test_bad_schema_no_dependency_read(package, mutation, monkeypatch):
    data = create(package)
    if mutation == 'version':
        data['version'] = True
    elif mutation == 'digest':
        data['files'][0]['sha256'] = 'invalid'
    elif mutation == 'duplicate':
        data['files'].append(data['files'][0].copy())
    elif mutation == 'empty':
        data['files'] = []
    elif mutation == 'role':
        data['files'][0]['role'] = []
    elif mutation == 'self':
        data['files'][0]['path'] = 'preview.json'
    elif mutation == 'unsafe':
        data['files'][-1]['path'] = '.env'
    else:
        data['extra'] = 1
    (package / 'preview.json').write_text(json.dumps(data))
    monkeypatch.setattr(p, '_digest', lambda *a: pytest.fail('unexpected dependency read'))
    assert p.check_sidecar(package, 'preview.json')['status'] == 'INVALID'


def test_bad_json_and_sidecar_link(package):
    (package / 'bad.json').write_text('{"version":1,"version":1}')
    assert p.check_sidecar(package, 'bad.json')['status'] == 'INVALID'
    (package / 'link.json').symlink_to(package / 'bad.json')
    assert p.check_sidecar(package, 'link.json')['status'] == 'INVALID'


def test_explicit_lists_only(package, monkeypatch):
    (package / '.env').write_text('synthetic do not read')
    monkeypatch.setattr(os, 'scandir', lambda *a: pytest.fail('no scanning'))
    create(package)
    assert p.check_sidecar(package, 'preview.json')['status'] == 'CURRENT'
    with pytest.raises(ValueError):
        p.build_sidecar(package, sources=[], outputs=['preview.html'])
    with pytest.raises(ValueError):
        p.build_sidecar(package, sources=['source.md'], outputs=['source.md'])


def test_cli(package, capsys):
    args = ['--root', str(package), '--sidecar', 'preview.json']
    assert p.main(['create', *args, '--source', 'source.md', '--output', 'preview.html',
                   '--asset', 'figure.png']) == 0
    assert p.main(['check', *args]) == 0
    (package / 'source.md').write_bytes(b'changed')
    assert p.main(['check', *args]) == 1
    assert p.main(['create', *args, '--source', 'source.md', '--output', 'preview.html']) == 2
    assert p.main(['check', '--root', str(package), '--sidecar', 'missing.json']) == 2
    assert 'CURRENT' in capsys.readouterr().out
