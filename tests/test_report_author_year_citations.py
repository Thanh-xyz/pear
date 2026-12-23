import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.check_report_citations import check_documents, check_text


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def registry():
    return json.loads((ROOT / 'examples/report_citation_registry_offline.json').read_text())


def test_actual_report_forms_have_path_line_and_entry(registry):
    text = ('Ong et al. (2024) (`arXiv:2406.18665`).\n'
            'Chen, Zaharia và Zou (2024) arXiv:2305.05176.')
    result = check_text(text, 'fixture.md', registry)
    assert [(m['line'], m['kind'], m['registry_key']) for m in result['registry_matches']] == [
        (1, 'author_year', 'routellm_ong_report'), (1, 'arxiv', 'routellm_ong_report'),
        (2, 'author_year', 'frugalgpt_chen_report'), (2, 'arxiv', 'frugalgpt_chen_report')]
    assert all(m['path'] == 'fixture.md' and m['metadata_status'] == 'unverified'
               for m in result['registry_matches'])
    assert result['status'] == 'UNCHECKED'
    assert result['source_content_verified'] is False


def test_missing_identifiers_remain_unchecked(registry):
    result = check_text('Other et al. (2025) arXiv:2501.12345 [@missing]', registry=registry)
    assert not result['registry_matches']
    assert sum(f['reason'] == 'citation_not_in_registry' for f in result['findings']) == 2
    assert result['status'] == 'UNCHECKED'


@pytest.mark.parametrize('mutation,reason', [
    ('alias', 'ambiguous_registry_alias'), ('arxiv', 'conflicting_registry_arxiv'),
    ('version', 'conflicting_registry_arxiv'), ('key', 'duplicate_registry_key')])
def test_registry_conflicts_fail_without_partial_matches(registry, mutation, reason):
    a, b = registry['entries']
    if mutation == 'alias':
        b['aliases'] += a['aliases']
    elif mutation in ('arxiv', 'version'):
        b['arxiv_ids'] += [a['arxiv_ids'][0] + ('v2' if mutation == 'version' else '')]
    else:
        b['key'] = a['key']
    result = check_text('Ong et al. (2024)', registry=registry)
    assert result['status'] == 'FAIL'
    assert not result['registry_matches']
    assert reason in [f['reason'] for f in result['findings']]


@pytest.mark.parametrize('registry', [{}, [], {'entries': [None]},
                                    {'entries': [{'key': 'x'}]}])
def test_malformed_registry_fails_even_without_documents(tmp_path, registry):
    assert check_documents(tmp_path, [], registry)['status'] == 'FAIL'


def test_no_claims_from_code_comments_or_links(registry):
    citation = 'Ong et al. (2024) arXiv:2406.18665'
    text = (f'```md\n{citation}\n```\n<!-- {citation}\n{citation} -->\n'
            f'    {citation}\n`{citation}`\n[{citation}](local.md)\n')
    assert check_text(text, registry=registry)['registry_matches'] == []


def test_numeric_regression_with_registry(registry):
    result = check_text('Use [1].\n## References\n[1] Example', registry=registry)
    assert result['status'] == 'PASS_SUBSET'
    assert result['citation_keys'] == {'1': [1]}
    assert result['registry_matches'] == []


def test_arxiv_version_and_heading(registry):
    result = check_text('## Ong et al. (2024) arXiv:2406.18665v2', registry=registry)
    assert len(result['registry_matches']) == 2


def test_unverified_is_required(registry):
    registry = copy.deepcopy(registry)
    registry['entries'][0]['metadata_status'] = 'verified'
    assert check_text('Ong et al. (2024)', registry=registry)['status'] == 'FAIL'


def test_cli_registry_and_unsafe_paths(tmp_path, registry):
    (tmp_path / 'doc.md').write_text('Ong et al. (2024)')
    (tmp_path / 'registry.json').write_text(json.dumps(registry))
    script = ROOT / 'scripts/check_report_citations.py'
    base = [sys.executable, str(script), '--repo-root', str(tmp_path)]
    run = subprocess.run(base + ['--registry', 'registry.json', 'doc.md'],
                         capture_output=True, text=True)
    assert run.returncode == 2
    assert json.loads(run.stdout)['documents'][0]['registry_matches'][0]['line'] == 1
    (tmp_path / 'outside.json').symlink_to(ROOT / 'examples/report_citation_registry_offline.json')
    for path in ['../registry.json', '.env', 'outside.json', 'missing.json']:
        run = subprocess.run(base + ['--registry', path, 'doc.md'], capture_output=True, text=True)
        assert run.returncode == 1
        assert json.loads(run.stdout)['source_content_verified'] is False
