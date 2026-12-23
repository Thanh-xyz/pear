import json
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.check_report_citations import check_documents, check_text


def reasons(result, kind=None):
    return [f['reason'] for f in result['findings'] if kind is None or f['kind'] == kind]


def test_defined_and_repeated_use():
    result = check_text('Text [1], again [1].\n## Tài liệu tham khảo\n[1] Example.\n')
    assert result['status'] == 'PASS_SUBSET'
    assert result['citation_occurrences'] == 2
    assert result['coverage'] is None
    assert result['source_content_verified'] is False


def test_missing_duplicate_and_unused_are_distinct():
    result = check_text('Text [1] [2].\n## References\n- [1] A\n- [1] B\n- [3] C')
    assert reasons(result, 'error') == ['missing_key', 'duplicate_key']
    assert reasons(result, 'unused') == ['unused_bibliography_key']
    assert result['status'] == 'FAIL'


@pytest.mark.parametrize('fence', ['```', '~~~~'])
def test_fences_and_inline_code_ignored(fence):
    result = check_text(f'{fence}md\n[9]\n## References\n[9] Hidden\n{fence}\n'
                        'Use [1] and `[8]`.\n## References\n[1] A')
    assert result['citation_keys'] == {'1': [6]}
    assert result['status'] == 'PASS_SUBSET'


@pytest.mark.parametrize('syntax', ['[@ong2024]', r'\cite{ong2024}', '[1, 2]',
                                    '[1–3]', 'Ong et al. (2024)'])
def test_unknown_citation_is_not_silent_pass(syntax):
    result = check_text(f'Use [1] plus {syntax}.\n## References\n[1] A')
    assert 'citation_like_syntax_not_supported' in reasons(result, 'unchecked')
    assert result['status'] == 'UNCHECKED'


def test_prose_only_and_no_bibliography_not_clean():
    result = check_text('Ong et al. (2024) discuss RouteLLM.')
    assert result['status'] == 'UNCHECKED'
    assert 'no_supported_citation_markers' in reasons(result)
    assert 'no_supported_bibliography_section' in reasons(result)


def test_section_boundary_and_unparsed_bibliography():
    result = check_text('## References\n[1] A\nAuthor (2020) prose\n## Appendix\n[2]')
    assert result['bibliography_keys'] == {'1': [2]}
    assert 'bibliography_line_not_parsed' in reasons(result)
    assert 'missing_key' in reasons(result)


def test_comments_images_links_and_pending_are_not_keys():
    result = check_text('<!-- [8]\n[9] -->\nText [1] [2](local.md) ![3](a.png) '
                        '[4][ref] [PENDING_TEST_RESULT]\n## References\n[1] A')
    assert result['citation_keys'] == {'1': [3]}
    assert result['status'] == 'PASS_SUBSET'


@pytest.mark.parametrize('tail', ['```\n[8]', '<!-- [8]', '    [8]'])
def test_unparsed_blocks_reported(tail):
    result = check_text('Use [1].\n## References\n[1] A\n## End\n' + tail)
    assert result['status'] == 'UNCHECKED'


def test_read_only_hash_and_cli(tmp_path):
    path = tmp_path / 'test.md'
    original = b'Text only.\r\n'
    path.write_bytes(original)
    result = check_documents(tmp_path, ['test.md'])
    assert result['status'] == 'UNCHECKED'
    assert path.read_bytes() == original
    script = Path(__file__).resolve().parents[1] / 'scripts/check_report_citations.py'
    run = subprocess.run([sys.executable, str(script), '--repo-root', str(tmp_path), 'test.md'],
                         capture_output=True, text=True)
    assert run.returncode == 2
    assert json.loads(run.stdout) == result


@pytest.mark.parametrize('name', ['../outside.md', '.env', '/tmp/outside.md', 'missing.md'])
def test_unsafe_or_missing_source(tmp_path, name):
    assert check_documents(tmp_path, [name])['status'] == 'FAIL'


def test_symlink_outside_root_not_read(tmp_path):
    root = tmp_path / 'root'
    root.mkdir()
    (tmp_path / 'outside.md').write_text('not read')
    (root / 'link.md').symlink_to(tmp_path / 'outside.md')
    assert check_documents(root, ['link.md'])['status'] == 'FAIL'


def test_empty_document_list_is_unchecked(tmp_path):
    assert check_documents(tmp_path, [])['status'] == 'UNCHECKED'


def test_heading_missing_key_has_correct_line():
    result = check_text('Text [1].\n## Claim [2]\n## References\n[1] A\n')
    assert result['status'] == 'FAIL'
    assert {'kind': 'error', 'reason': 'missing_key', 'line': 2, 'key': '2'} in result['findings']


def test_heading_defined_key_is_used():
    result = check_text('Text [1].\n## Claim [2]\n## References\n[1] A\n[2] B\n')
    assert result['status'] == 'PASS_SUBSET'
    assert result['citation_keys']['2'] == [2]
    assert result['findings'] == []


@pytest.mark.parametrize('syntax', ['[@ong2024]', r'\cite{ong2024}', '[2, 3]'])
def test_heading_unsupported_citation_is_unchecked(syntax):
    result = check_text(f'Text [1].\n## Claim {syntax}\n## References\n[1] A\n')
    assert result['status'] == 'UNCHECKED'
    assert any(f['reason'] == 'citation_like_syntax_not_supported' and f['line'] == 2
               for f in result['findings'])


def test_heading_ending_bibliography_is_scanned():
    result = check_text('Text [1].\n## References\n[1] A\n[2] B\n## Claim [2]\n')
    assert result['status'] == 'PASS_SUBSET'
    assert result['citation_keys']['2'] == [5]
    assert result['findings'] == []


def test_subheading_within_bibliography_is_explicitly_unchecked():
    result = check_text('Text [1].\n## References\n[1] A\n### Group [2]\n')
    assert result['status'] == 'UNCHECKED'
    assert any(f['reason'] == 'bibliography_line_not_parsed' and f['line'] == 4
               for f in result['findings'])
