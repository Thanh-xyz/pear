import ast
import json
from pathlib import Path

import pytest

from scripts.check_readme_command_inventory import blocks, check_inventory, fingerprint, inspect_commands, main

ROOT = Path(__file__).resolve().parents[1]


def fixture(root, command='python scripts/safe.py', classification='offline'):
    (root / 'scripts').mkdir(exist_ok=True)
    source = root / 'scripts/safe.py'
    source.write_text('print("fixture only")\n')
    text = '# Fixture\n```bash\n' + command + '\n```\n'
    (root / 'README.md').write_text(text)
    block = blocks(text)[0]
    return dict(schema_version=1, readme_sha256=fingerprint(text), blocks=[dict(
        line=block['line'], anchor=block['anchor'], sha256=block['sha256'],
        classification=classification, reason='Reviewed fixture',
        evidence=[dict(path='scripts/safe.py', sha256=fingerprint(source.read_text()), basis='Literal print only')])])


def reasons(root, inv):
    return {f['reason'] for f in check_inventory(root, inv)['findings']}


def test_valid_fixture(tmp_path):
    result = check_inventory(tmp_path, fixture(tmp_path))
    assert result['status'] == 'PASS'
    assert result['executed_verified'] is None


def test_new_command_block(tmp_path):
    inv = fixture(tmp_path)
    with (tmp_path / 'README.md').open('a') as stream:
        stream.write('```sh\npython scripts/safe.py\n```\n')
    assert 'unclassified_new_block' in reasons(tmp_path, inv)


def test_stale_fingerprint(tmp_path):
    inv = fixture(tmp_path)
    inv['blocks'][0]['sha256'] = 'old'
    assert 'stale_block_fingerprint' in reasons(tmp_path, inv)


def test_missing_entrypoint(tmp_path):
    inv = fixture(tmp_path)
    (tmp_path / 'scripts/safe.py').unlink()
    assert 'missing_entrypoint:scripts/safe.py' in reasons(tmp_path, inv)


@pytest.mark.parametrize('command', ['python -m scripts.run_models --tier flash',
    'python scripts/run_models.py --tier flash',
    'python -m eval.benchmark_live',
    'curl https://invalid.example', 'python -m pip install anything',
    '.venv/bin/uvicorn proxy.app:app --host 127.0.0.1', 'python -m demo.app'])
def test_live_cannot_be_offline(tmp_path, command):
    assert 'live_declared_offline' in reasons(tmp_path, fixture(tmp_path, command))


@pytest.mark.parametrize('pattern', ['[g]rader_cases.jsonl', '[!x]rader_cases.jsonl',
                                    'grader_cases[[:digit:]].jsonl'])
def test_glob_expansion_requires_unknown_through_inventory(tmp_path, pattern):
    inv = fixture(tmp_path, 'python -m scripts.audit_grader --cases tests/fixtures/' + pattern)
    result = check_inventory(tmp_path, inv)
    assert result['status'] == 'FAIL'
    assert 'unsupported_requires_unknown' in {f['reason'] for f in result['findings']}
    assert result['blocks'][0]['commands'][0]['syntax'] == 'unknown'
    assert result['blocks'][0]['verification'] == 'unknown'
    inv['blocks'][0]['classification'] = 'unknown'
    assert check_inventory(tmp_path, inv)['status'] == 'WARN'


@pytest.mark.parametrize('command', [
    'python -m scripts."run_models" --tier flash',
    "python -m scripts.run_''models --tier flash",
    'python scripts/"run_models".py --tier flash',
    'python -m "pi"p install anything',
    '.venv/bin/"uvi"corn proxy."app":app',
])
def test_quote_concatenation_live_veto_through_inventory(tmp_path, command):
    inv = fixture(tmp_path, command)
    # Existing entrypoints and valid source evidence isolate the veto regression.
    for name in ('scripts/run_models.py', 'proxy/app.py'):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text('# fixture; never imported or executed\n')
    result = check_inventory(tmp_path, inv)
    assert result['status'] == 'FAIL'
    assert 'live_declared_offline' in {f['reason'] for f in result['findings']}
    block = result['blocks'][0]
    assert block['commands'][0]['syntax'] == 'supported'
    assert not block['commands'][0]['issues']
    assert block['live_risks']
    assert block['verification'] == 'unknown'


@pytest.mark.parametrize('command', ['python scripts/safe.py \\\n+ --foo bar', 'python $SCRIPT', 'echo hi && python scripts/safe.py',
    'python -c "print(1)"', 'source .venv/bin/activate'])
def test_unsupported_requires_unknown(tmp_path, command):
    inv = fixture(tmp_path, command)
    assert 'unsupported_requires_unknown' in reasons(tmp_path, inv)
    inv['blocks'][0]['classification'] = 'unknown'
    assert check_inventory(tmp_path, inv)['status'] == 'WARN'


@pytest.mark.parametrize('command', [
    'python scripts/safe.py ~/cases.jsonl',
    'python scripts/safe.py ~user/cases.jsonl',
    'python scripts/safe.py ~+/cases.jsonl',
    'python scripts/safe.py "~/cases.jsonl"',
    'uvicorn',
    'python -m uvicorn',
    'uvicorn --port 8000',
])
def test_tilde_or_missing_uvicorn_target_requires_unknown(tmp_path, command):
    inv = fixture(tmp_path, command, classification='offline')
    result = check_inventory(tmp_path, inv)
    assert result['status'] == 'FAIL'
    assert 'unsupported_requires_unknown' in {f['reason'] for f in result['findings']}
    assert result['blocks'][0]['commands'][0]['syntax'] == 'unknown'
    assert result['blocks'][0]['verification'] == 'unknown'
    inv['blocks'][0]['classification'] = 'unknown'
    result = check_inventory(tmp_path, inv)
    assert result['status'] == 'WARN'
    assert not result['findings']
    assert result['blocks'][0]['verification'] == 'unknown'


def test_evidence_hash_and_private_path(tmp_path):
    inv = fixture(tmp_path)
    inv['blocks'][0]['evidence'][0]['sha256'] = 'stale'
    assert 'stale_evidence_fingerprint' in reasons(tmp_path, inv)
    inv['blocks'][0]['evidence'][0]['path'] = '.env'
    assert 'invalid_evidence' in reasons(tmp_path, inv)


def test_symlink_escape(tmp_path):
    root = tmp_path / 'repo'
    root.mkdir()
    inv = fixture(root)
    (root / 'scripts/safe.py').unlink()
    (root / 'scripts/safe.py').symlink_to(tmp_path / 'outside.py')
    assert 'unsafe_entrypoint:scripts/safe.py' in reasons(root, inv)


def test_module_and_pytest_paths(tmp_path):
    fixture(tmp_path)
    commands = inspect_commands(tmp_path, 'python -m scripts.safe\npython -m pytest tests/missing.py')
    assert commands[0]['entrypoints'] == ['scripts/safe.py']
    assert commands[1]['issues'] == ['missing_entrypoint:tests/missing.py']


def test_fences_and_duplicate_anchors():
    text = '# Tiếng Việt!\n~~~bash\necho hi\n~~~\n# Tiếng Việt!\n```sh\necho bye\n```\n```python\nx=1\n```'
    assert [b['anchor'] for b in blocks(text)] == ['tiếng-việt', 'tiếng-việt-1']
    with pytest.raises(ValueError, match='unclosed'):
        blocks('```bash\noops')


def test_no_execution_api_in_checker():
    tree = ast.parse((ROOT / 'scripts/check_readme_command_inventory.py').read_text())
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module]
            assert not set(names) & {'subprocess', 'os', 'importlib', 'socket', 'requests'}
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {'exec', 'eval', 'compile', '__import__'}


def test_actual_readme_inventory():
    result = check_inventory(ROOT)
    assert not result['findings'], json.dumps(result['findings'], ensure_ascii=False)
    assert result['blocks']
    assert result['executed_verified'] is None


def test_cli(tmp_path, capsys):
    inv = fixture(tmp_path)
    (tmp_path / 'examples').mkdir()
    (tmp_path / 'examples/readme_command_inventory.json').write_text(json.dumps(inv))
    assert main(['--repo-root', str(tmp_path)]) == 0
    assert 'static_verified' in capsys.readouterr().out
