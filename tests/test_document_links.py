from pathlib import Path
from urllib.parse import quote

import pytest

from scripts.check_document_links import check_document_links, heading_anchors, main


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def test_unicode_duplicates_and_encoded_fragment(tmp_path):
    write(tmp_path, 'a.md', '# Tiếng Việt!\n# Tiếng Việt!\n# tiếng-việt-1\n'
          f'[a](#{quote("tiếng-việt")}) [b](#tiếng-việt-1) [c](#tiếng-việt-1-1)')
    result = check_document_links(tmp_path, ['a.md'])
    assert result['status'] == 'PASS'
    assert result['counts']['checked'] == 3


def test_broken_target_and_anchor(tmp_path):
    write(tmp_path, 'a.md', '# A\n[x](missing.md)\n[x](#no)')
    result = check_document_links(tmp_path, ['a.md'])
    assert [(f['line'], f['reason']) for f in result['findings']] == [(2, 'missing_file'), (3, 'missing_anchor')]
    assert all(set(('path', 'line', 'target', 'reason')) <= f.keys() for f in result['findings'])


def test_relative_files_and_allowlist(tmp_path):
    write(tmp_path, 'docs/a.md', '[x](../b.md#title) [f](../file.txt)')
    write(tmp_path, 'b.md', '# Title')
    write(tmp_path, 'file.txt', 'not read')
    assert check_document_links(tmp_path, ['docs/a.md', 'b.md'])['status'] == 'PASS'
    assert check_document_links(tmp_path, ['docs/a.md'])['status'] == 'WARN'


def test_skips_fences_images_external_and_code(tmp_path):
    write(tmp_path, 'a.md', '~~~md\n[x](bad)\n```\n[x](bad)\n~~~~\n'
          '````\n[x](bad)\n```\n[x](bad)\n````\n'
          '![pic](missing.png) [x](https://invalid.example) [m](mailto:a@b) [n](//example.org)\n'
          '`[x](bad)`')
    result = check_document_links(tmp_path, ['a.md'])
    assert result['status'] == 'PASS'
    assert result['counts']['checked'] == 0
    assert result['counts']['external_skipped'] == 3
    assert result['counts']['images_skipped'] == 1


@pytest.mark.parametrize('text', ['[x][ref]\n[ref]: b.md', '[shortcut]', '[x](a(b).md)', '<a href="x">x</a>'])
def test_unsupported_is_not_pass(tmp_path, text):
    write(tmp_path, 'a.md', text)
    result = check_document_links(tmp_path, ['a.md'])
    assert result['status'] == 'WARN'
    assert result['counts']['unsupported'] >= 1


def test_no_links_and_cli(tmp_path, capsys):
    write(tmp_path, 'a.md', '# Plain\nNo links here.')
    assert main(['--repo-root', str(tmp_path), '--document', 'a.md']) == 0
    assert '"checked": 0' in capsys.readouterr().out


def test_security_no_private_or_outside_reads(tmp_path, monkeypatch):
    root = tmp_path / 'repo'
    root.mkdir()
    write(tmp_path, 'outside.md', '# Secret')
    (root / 'escape.md').symlink_to(tmp_path / 'outside.md')
    write(root, 'a.md', '[x](../outside.md) [y](escape.md#secret) [z](%2eenv) [w](/etc/passwd)')
    original = Path.read_text

    def guarded(path, *args, **kwargs):
        assert path == root / 'a.md'
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'read_text', guarded)
    result = check_document_links(root, ['a.md', '.env', 'escape.md'])
    assert result['status'] == 'FAIL'
    assert result['counts']['errors'] == 6


def test_setext_formatting_and_fence_headings():
    assert heading_anchors('Title\n===\n## **Bold** `code`\n```\n# Hidden\n```') == {'title', 'bold-code'}


def test_missing_source_and_cli_warn_fail(tmp_path, capsys):
    assert main(['--repo-root', str(tmp_path), '--document', 'missing.md']) == 1
    write(tmp_path, 'a.md', '[shortcut]')
    assert main(['--repo-root', str(tmp_path), '--document', 'a.md']) == 2
