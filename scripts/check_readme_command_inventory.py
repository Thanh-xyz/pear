"""Read-only fenced-shell inventory validation. Never imports or runs entrypoints."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shlex
import unicodedata

SHELLS = {'bash', 'sh', 'shell', 'console', 'zsh'}
CLASSES = {'offline', 'live', 'manual', 'unknown'}


def fingerprint(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def blocks(text):
    """ATX anchors (Unicode, duplicate suffixes); exact LF-normalized fence body."""
    result, seen = [], set()
    anchor, opened, body = '', None, []
    for line, raw in enumerate(text.splitlines(), 1):
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', raw)
        if opened:
            if marker and marker[1][0] == opened[0][0] and len(marker[1]) >= len(opened[0]) and not marker[2].strip():
                if opened[1] in SHELLS:
                    content = '\n'.join(body) + ('\n' if body else '')
                    result.append(dict(line=opened[2], anchor=anchor, sha256=fingerprint(content), content=content))
                opened, body = None, []
            else:
                body.append(raw)
            continue
        if marker:
            opened = (marker[1], marker[2].strip().lower(), line)
            continue
        heading = re.match(r'^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$', raw)
        if heading:
            slug = ''.join(c for c in heading[1].lower() if c.isspace() or c in '-_' or unicodedata.category(c)[0] in 'LNM')
            slug = re.sub(r'\s', '-', slug)
            anchor, suffix = slug, 0
            while anchor in seen:
                suffix += 1
                anchor = f'{slug}-{suffix}'
            seen.add(anchor)
    if opened and opened[1] in SHELLS:
        raise ValueError('unclosed_shell_fence')
    return result


def safe_file(root, name):
    """Reject private/out-of-root paths, including symlink destinations, before reads."""
    path = Path(name)
    if path.is_absolute() or any(p.startswith('.') and p != '.' for p in path.parts):
        raise ValueError('unsafe_or_private_path')
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root) or any(p.startswith('.') or p.lower() in {'auth', 'secrets', 'credentials'} for p in resolved.relative_to(root).parts):
        raise ValueError('unsafe_or_private_path')
    return resolved


def inspect_commands(root, content):
    """Only simple literal Python script/module, pytest and uvicorn forms supported.

    Continuations are deliberately NOT joined. Shell variables/operators/heredocs
    are unsupported. Third-party modules are recorded, not imported or resolved.
    """
    commands = []
    for raw in content.splitlines():
        if not raw.strip() or raw.lstrip().startswith('#'):
            continue
        item = dict(command=raw, syntax='supported', entrypoints=[], issues=[])
        commands.append(item)
        if re.search(r'[\\$`|&;<>\n*?{}()\[\]~]', raw):
            item.update(syntax='unknown', issues=['unsupported_shell_syntax'])
            continue
        try:
            args = shlex.split(raw, comments=True)
        except ValueError:
            item.update(syntax='unknown', issues=['invalid_shell_quoting'])
            continue
        if not args:
            continue
        exe, rest = Path(args[0]).name, args[1:]
        target = None
        if exe in {'python', 'python3'}:
            if len(rest) >= 2 and rest[0] == '-m':
                module, rest = rest[1], rest[2:]
                if module.split('.')[0] in {'scripts', 'src', 'eval', 'demo', 'proxy', 'examples'}:
                    if not re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*', module):
                        item['issues'].append('invalid_module')
                    else:
                        target = module.replace('.', '/') + '.py'
                elif module not in {'pytest', 'pip', 'venv'}:
                    item['syntax'] = 'unknown'
                    item['issues'].append('unresolved_external_module')
                exe = module
            elif rest and rest[0].endswith('.py'):
                target, rest = rest[0], rest[1:]
            else:
                item.update(syntax='unknown', issues=['unsupported_python_form'])
        elif exe not in {'pytest', 'uvicorn'}:
            item.update(syntax='unknown', issues=['unsupported_executable'])
        if exe == 'uvicorn':
            if not rest or rest[0].startswith('-'):
                item.update(syntax='unknown', issues=['unsupported_uvicorn_missing_target'])
            else:
                target = rest[0].split(':')[0].replace('.', '/') + '.py'
        if target:
            item['entrypoints'].append(target)
        if exe == 'pytest':
            item['entrypoints'].extend(a.split('::')[0] for a in rest if a.startswith('tests/') and a.split('::')[0].endswith('.py'))
        for name in item['entrypoints']:
            try:
                if not safe_file(root, name).is_file():
                    item['issues'].append('missing_entrypoint:' + name)
            except ValueError:
                item['issues'].append('unsafe_entrypoint:' + name)
    return commands


def live_risks(content):
    # Conservative veto, not a proof of absence of network/API side effects.
    patterns = {
        'network_or_install': r'\b(curl|wget|pip|ollama)\b',
        'production_proxy_or_demo': r'\b(proxy[./]app|demo[./]app)\b',
        'model_probe': r'\bscripts[./]check_setup\b',
        'translation_or_inference': r'\bscripts[./](translate_math|run_models|collect_cascade|run_cascade|collect_labels_extended)\b',
        'live_benchmark': r'\beval[./]benchmark_live\b',
        'source_download': r'\bscripts[./]fetch_data\b',
    }
    # Use the same lexical normalization as entrypoint inspection: shell quote
    # concatenation must not hide a module/executable from the veto. Keep a raw
    # scan too, since unsupported shell forms cannot be normalized reliably.
    scanned = []
    for raw in content.splitlines():
        scanned.append(raw.split('#', 1)[0])
        try:
            scanned.append(' '.join(shlex.split(raw, comments=True)))
        except ValueError:
            pass  # Raw scan remains; inspection separately marks syntax unknown.
    code = '\n'.join(scanned)
    return [name for name, pattern in patterns.items() if re.search(pattern, code)]


def check_inventory(repo_root, inventory=None):
    root = Path(repo_root).resolve()
    text = safe_file(root, 'README.md').read_text(encoding='utf-8')
    if inventory is None:
        inventory = json.loads(safe_file(root, 'examples/readme_command_inventory.json').read_text(encoding='utf-8'))
    findings, results = [], []

    def finding(line, reason):
        findings.append(dict(line=line, reason=reason))

    if inventory.get('schema_version') != 1:
        finding(0, 'invalid_schema_version')
    if inventory.get('readme_sha256') != fingerprint(text):
        finding(0, 'stale_readme_fingerprint')
    entries = inventory.get('blocks', [])
    indexed = {}
    for entry in entries:
        key = (entry.get('line'), entry.get('anchor'))
        if key in indexed:
            finding(key[0], 'duplicate_inventory_entry')
        indexed[key] = entry
    try:
        extracted = blocks(text)
    except ValueError as exc:
        finding(0, str(exc))
        extracted = []
    for block in extracted:
        findings_before = len(findings)
        line = block['line']
        entry = indexed.pop((line, block['anchor']), None)
        analysis = inspect_commands(root, block['content'])
        risks = live_risks(block['content'])
        result = dict(block, commands=analysis, live_risks=risks, verification='unknown')
        results.append(result)
        for command in analysis:
            for issue in command['issues']:
                if issue.startswith(('missing_', 'unsafe_', 'invalid_module')):
                    finding(line, issue)
        if entry is None:
            finding(line, 'unclassified_new_block')
            continue
        kind = entry.get('classification')
        result['classification'] = kind
        if entry.get('sha256') != block['sha256']:
            finding(line, 'stale_block_fingerprint')
        if kind not in CLASSES or not entry.get('reason'):
            finding(line, 'invalid_classification_or_reason')
        unsupported = any(c['syntax'] == 'unknown' for c in analysis)
        if unsupported and kind != 'unknown':
            finding(line, 'unsupported_requires_unknown')
        if kind == 'offline' and risks:
            finding(line, 'live_declared_offline')
        evidence = entry.get('evidence', [])
        if kind == 'offline' and not evidence:
            finding(line, 'offline_requires_reviewed_evidence')
        for proof in evidence:
            try:
                path = safe_file(root, proof['path'])
                if path.suffix not in {'.py', '.md'} or not path.is_file():
                    raise ValueError('invalid_evidence_file')
                if fingerprint(path.read_text(encoding='utf-8')) != proof.get('sha256'):
                    finding(line, 'stale_evidence_fingerprint')
                if not proof.get('basis'):
                    finding(line, 'missing_evidence_basis')
            except (KeyError, ValueError, OSError):
                finding(line, 'invalid_evidence')
        if len(findings) == findings_before and not unsupported and kind in CLASSES and kind != 'unknown':
            result['verification'] = 'static_verified'
    for line, _ in indexed:
        finding(line, 'orphan_inventory_entry')
    counts = Counter(r.get('classification', 'unclassified') for r in results)
    return dict(status='FAIL' if findings else 'WARN' if any(r['verification'] == 'unknown' for r in results) else 'PASS',
                counts=dict(counts), findings=findings, blocks=results,
                executed_verified=None, readme_sha256=fingerprint(text))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-root', type=Path, default=Path('.'))
    args = parser.parse_args(argv)
    try:
        result = check_inventory(args.repo_root)
    except (OSError, ValueError, TypeError) as exc:
        result = dict(status='FAIL', error=type(exc).__name__)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {'PASS': 0, 'FAIL': 1, 'WARN': 2}[result['status']]


if __name__ == '__main__':
    raise SystemExit(main())
