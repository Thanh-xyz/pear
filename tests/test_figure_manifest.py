import copy
import hashlib
import json
from pathlib import Path

import pytest

from scripts.check_figure_manifest import main, validate_manifest


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def bundle(tmp_path):
    template = Path(__file__).resolve().parents[1] / 'examples/figure_manifest_offline.json'
    data = json.loads(template.read_text())
    root = tmp_path / 'inventory'
    root.mkdir()
    (root / 'generated').mkdir()
    source = b'x,y\n1,2\n2,3\n3,1\n'
    (root / 'generated/data.csv').write_bytes(source)
    for i, entry in enumerate(data['figures']):
        # Synthetic geometry is intentionally not a visual QA fixture.
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg"><title>{entry["kind"]}</title>'
               f'<path d="M0 0 L{i + 1} 3"/></svg>').encode()
        (root / entry['path']).write_bytes(svg)
        entry['sha256'] = sha(svg)
        entry['provenance']['sha256'] = sha(source)
    manifest = root / 'manifest.json'
    manifest.write_text(json.dumps(data))
    docs = tmp_path / 'docs'
    docs.mkdir()
    md = docs / 'report.md'
    md.write_text('\n'.join(f'![demo](../inventory/{e["path"]})' for e in data['figures']))
    return md, manifest, data


def codes(result):
    return {f['code'] for f in result['findings']}


def save(bundle):
    bundle[1].write_text(json.dumps(bundle[2]))


def test_pass_readonly_cli_relative_repeat(bundle, capsys, monkeypatch):
    md, manifest, _ = bundle
    md.write_text(md.read_text() + '\n![repeat](../inventory/generated/./scatter.svg "title")')
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in md.parent.parent.rglob('*') if p.is_file()}
    monkeypatch.chdir(md.parent)
    assert main(['--markdown', 'report.md', '--manifest', '../inventory/manifest.json']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result == dict(status='PASS', references=5, unique_figures=4, checked=4,
                          findings=[], visual_qa='not_reviewed')
    assert before == {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in before}


@pytest.mark.parametrize('field', ['caption', 'kind', 'scope', 'axes', 'provenance', 'sha256'])
def test_missing_metadata(bundle, field):
    del bundle[2]['figures'][0][field]
    save(bundle)
    assert 'metadata_missing' in codes(validate_manifest(*bundle[:2]))


@pytest.mark.parametrize('role', ['figure', 'source'])
@pytest.mark.parametrize('mode,expected', [('missing', 'file_missing'), ('changed', 'hash_mismatch')])
def test_missing_and_mismatch(bundle, role, mode, expected):
    md, manifest, data = bundle
    entry = data['figures'][0]
    path = manifest.parent / (entry['path'] if role == 'figure' else entry['provenance']['artifact'])
    if mode == 'missing':
        path.unlink()
    else:
        path.write_bytes(b'changed')
    result = validate_manifest(md, manifest)
    assert result['status'] == 'FAIL'
    assert any(f['code'] == expected and f['role'] == role for f in result['findings'])


def test_manifest_missing_cli(bundle, capsys):
    bundle[1].unlink()
    assert main(['--markdown', str(bundle[0]), '--manifest', str(bundle[1])]) == 1
    assert codes(json.loads(capsys.readouterr().out)) == {'manifest_missing'}


@pytest.mark.parametrize('payload', ['{', '[]', 'null', '{"version":1,"version":1,"figures":[]}',
                                      '{"version":true,"figures":[]}'])
def test_invalid_manifest(bundle, payload):
    bundle[1].write_text(payload)
    assert codes(validate_manifest(*bundle[:2])) == {'manifest_invalid'}


@pytest.mark.parametrize('reference', ['![x][ref]', '![x]', '<img src="x.svg">',
    '<picture>', '![x](https://example.org/a.png)', '![x](data:image/png;base64,x)',
    '![x](/absolute.svg)', '![x](a%20b.svg)', '![x](a(b).svg)', '![x](a.svg#part)'])
def test_unsupported_fails(bundle, reference):
    bundle[0].write_text(reference)
    assert 'unsupported_reference' in codes(validate_manifest(*bundle[:2]))


@pytest.mark.parametrize('reference', [
    '![outer ![inner](inner.svg)](missing-outer.svg)',
    '![outer [nested] ![inner](inner.svg)](missing-outer.svg)',
    '![outer ![inner](inner.svg)](missing-outer.svg) ![valid](inner.svg)',
])
def test_nested_brackets_rejected_before_inner_extraction(bundle, reference):
    md, manifest, data = bundle
    entry = data['figures'][0]
    inner = md.parent / 'inner.svg'
    inner.write_bytes((manifest.parent / entry['path']).read_bytes())
    entry['path'] = '../docs/inner.svg'
    save(bundle)
    assert not (md.parent / 'missing-outer.svg').exists()
    # The inner file, source and ready metadata really pass when standalone.
    md.write_text('![inner](inner.svg)')
    assert validate_manifest(md, manifest)['status'] == 'PASS'
    md.write_text(reference)
    result = validate_manifest(md, manifest)
    assert result['status'] == 'FAIL'
    assert codes(result) == {'unsupported_reference'}
    assert result['unique_figures'] == result['checked'] == 0


def test_ignored_code_comments_and_empty_not_pass(bundle):
    bundle[0].write_text('```md\n![x](none.svg)\n```\n<!-- ![x](none.svg) -->\n'
                         '`![x](none.svg)`\n    ![x](none.svg)\nPending figure')
    result = validate_manifest(*bundle[:2])
    assert codes(result) == {'no_image_references'}


@pytest.mark.parametrize('status', ['pending', None, 'not_reviewed'])
def test_pending_never_accepted(bundle, status):
    bundle[2]['figures'][0]['status'] = status
    save(bundle)
    assert 'figure_not_ready' in codes(validate_manifest(*bundle[:2]))


def test_missing_entry_and_file_both_reported(bundle):
    bundle[2]['figures'].pop(0)
    save(bundle)
    (bundle[1].parent / 'generated/scatter.svg').unlink()
    assert {'metadata_missing', 'file_missing'} <= codes(validate_manifest(*bundle[:2]))


def test_duplicate_manifest_normalized_path(bundle):
    entry = copy.deepcopy(bundle[2]['figures'][0])
    entry['path'] = './' + entry['path']
    bundle[2]['figures'].append(entry)
    save(bundle)
    assert 'manifest_entry_invalid' in codes(validate_manifest(*bundle[:2]))


@pytest.mark.parametrize('axes,valid', [({'not_applicable': 'Polar chart axes explained separately'}, True),
    ({'not_applicable': ''}, False), ({'x': {'label': 'x', 'unit': 'unitless'}}, False),
    ({'x': {'label': 'x', 'unit': ''}, 'y': {'label': 'y', 'unit': 'ms'}}, False),
    ({'not_applicable': 'no axes', 'x': {}}, False)])
def test_axes_contract(bundle, axes, valid):
    bundle[2]['figures'][0]['axes'] = axes
    save(bundle)
    assert (validate_manifest(*bundle[:2])['status'] == 'PASS') is valid


def test_histogram_uppercase_digest(bundle):
    entry = bundle[2]['figures'][2]
    entry['kind'] = 'histogram'
    entry['sha256'] = entry['sha256'].upper()
    save(bundle)
    assert validate_manifest(*bundle[:2])['status'] == 'PASS'


@pytest.mark.parametrize('field,value', [('path', []), ('kind', {}), ('provenance', []),
                                        ('sha256', 4), ('axes', [])])
def test_malformed_entries_do_not_crash(bundle, field, value):
    bundle[2]['figures'][0][field] = value
    save(bundle)
    assert validate_manifest(*bundle[:2])['status'] == 'FAIL'


def test_symlink_and_sensitive_path_rejected(bundle):
    md, manifest, data = bundle
    path = manifest.parent / data['figures'][0]['path']
    path.unlink()
    path.symlink_to(manifest)
    assert 'file_unreadable' in codes(validate_manifest(md, manifest))
    data['figures'][0]['provenance']['artifact'] = '.env'
    save(bundle)
    assert 'file_unreadable' in codes(validate_manifest(md, manifest))
