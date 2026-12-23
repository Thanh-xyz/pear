"""Read-only figure metadata/provenance checks; never a visual QA certificate."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from urllib.parse import urlsplit


KINDS = {'scatter', 'line', 'bar', 'histogram', 'diagram', 'image'}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _read(path):
    """No network, symlinks, special files or credential-like paths (POSIX)."""
    path = Path(os.path.abspath(path))
    forbidden = {'.secrets', '.ssh', '.aws', '.codex', '.opencode', 'auth.json'}
    if any(p.lower().startswith('.env') or p.lower() in forbidden
           or any(word in p.lower() for word in ('secret', 'credential', 'api_key'))
           or p.lower().endswith(('.key', '.pem', '.p12', '.pfx')) for p in path.parts):
        raise ValueError('unsafe_path')
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        child = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(child, 'rb') as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise ValueError('not_regular_file')
            return handle.read()
    finally:
        os.close(fd)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_key')
        result[key] = value
    return result


def _local(base, name):
    if (not _text(name) or re.search(r'[\s\\<>\x00-\x1f]', name)
            or any(c in name for c in '()%') or urlsplit(name).scheme
            or urlsplit(name).netloc or '?' in name or '#' in name
            or Path(name).is_absolute()):
        raise ValueError('unsupported_reference')
    return Path(os.path.abspath(base / name))


def _references(text):
    """Conservative line-based Markdown subset; unsupported image syntax fails."""
    text = re.sub(r'<!--.*?-->', lambda m: '\n' * m[0].count('\n'), text, flags=re.S)
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        marker = re.match(r'^\s{0,3}(`{3,}|~{3,})', line)
        if marker:
            token = marker[1]
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence or line.startswith(('    ', '\t')):
            continue
        line = re.sub(r'(`+).*?\1', '', line)
        # Reject the whole line before extracting anything: otherwise an inner
        # image can be mistaken for a supported standalone reference and hide
        # the outer destination. Nested brackets are outside our subset.
        if re.search(r'!\[[^\]\n]*\[', line):
            yield number, line.strip(), False
            continue
        pattern = r'!\[[^\[\]\n]*\]\(([^\s()]+)(?:\s+"[^"\n]*")?\)'
        matches = list(re.finditer(pattern, line))
        for match in matches:
            yield number, match[1], True
        remainder = re.sub(pattern, '', line)
        for match in re.finditer(r'!\[|<img\b|<picture\b', remainder, re.I):
            yield number, remainder[match.start():].strip(), False


def _metadata(entry):
    errors = []
    for field in ('caption', 'scope'):
        if not _text(entry.get(field)):
            errors.append(field)
    kind = entry.get('kind')
    if not isinstance(kind, str) or kind not in KINDS:
        errors.append('kind')
    axes = entry.get('axes')
    if not isinstance(axes, dict):
        errors.append('axes')
    elif 'not_applicable' in axes:
        if not _text(axes['not_applicable']) or any(k in axes for k in ('x', 'y')):
            errors.append('axes.not_applicable')
    else:
        for axis in ('x', 'y'):
            value = axes.get(axis)
            if not isinstance(value, dict) or not _text(value.get('label')) or not _text(value.get('unit')):
                errors.append('axes.' + axis)
    provenance = entry.get('provenance')
    if not isinstance(provenance, dict) or not _text(provenance.get('description')):
        errors.append('provenance.description')
    return errors


def validate_manifest(markdown, manifest):
    """All paths explicit; figure and source paths relative to manifest, refs to MD."""
    result = {'status': 'FAIL', 'references': 0, 'unique_figures': 0,
              'checked': 0, 'findings': [], 'visual_qa': 'not_reviewed'}

    def issue(code, **detail):
        result['findings'].append({'code': code, **detail})

    try:
        document = _read(markdown).decode('utf-8')
    except (OSError, ValueError, UnicodeError):
        issue('markdown_unreadable')
        return result
    try:
        data = json.loads(_read(manifest), object_pairs_hook=_pairs)
        if (not isinstance(data, dict) or type(data.get('version')) is not int
                or data['version'] != 1 or not isinstance(data.get('figures'), list)):
            raise ValueError('schema')
    except FileNotFoundError:
        issue('manifest_missing')
        return result
    except (OSError, ValueError, UnicodeError, RecursionError):
        issue('manifest_invalid')
        return result
    base = Path(manifest).absolute().parent
    inventory = {}
    for index, entry in enumerate(data['figures']):
        try:
            if not isinstance(entry, dict):
                raise ValueError('entry')
            path = _local(base, entry.get('path'))
            if path in inventory:
                raise ValueError('duplicate')
            inventory[path] = entry
        except (ValueError, TypeError):
            issue('manifest_entry_invalid', index=index)

    def check_file(path, digest, role):
        if not isinstance(digest, str) or not re.fullmatch('[a-fA-F0-9]{64}', digest):
            issue('metadata_missing', path=str(path), fields=[role + '.sha256'])
        try:
            actual = hashlib.sha256(_read(path)).hexdigest()
        except FileNotFoundError:
            issue('file_missing', path=str(path), role=role)
            return
        except (OSError, ValueError):
            issue('file_unreadable', path=str(path), role=role)
            return
        if isinstance(digest, str) and re.fullmatch('[a-fA-F0-9]{64}', digest) and actual != digest.lower():
            issue('hash_mismatch', path=str(path), role=role)

    seen = set()
    for line, target, supported in _references(document):
        result['references'] += 1
        try:
            if not supported:
                raise ValueError('syntax')
            path = _local(Path(markdown).absolute().parent, target)
        except (ValueError, TypeError):
            issue('unsupported_reference', line=line, reference=target)
            continue
        if path in seen:
            continue
        seen.add(path)
        entry = inventory.get(path)
        if entry is None:
            issue('metadata_missing', path=str(path), fields=['manifest_entry'])
            # Missing metadata must not conceal a missing image file.
            check_file(path, None, 'figure')
            continue
        errors = _metadata(entry)
        if errors:
            issue('metadata_missing', path=str(path), fields=errors)
        if entry.get('status') != 'ready':
            issue('figure_not_ready', path=str(path))
        check_file(path, entry.get('sha256'), 'figure')
        provenance = entry.get('provenance')
        if isinstance(provenance, dict):
            try:
                source = _local(base, provenance.get('artifact'))
            except (ValueError, TypeError):
                issue('metadata_missing', path=str(path), fields=['provenance.artifact'])
            else:
                check_file(source, provenance.get('sha256'), 'source')
        else:
            issue('metadata_missing', path=str(path), fields=['provenance'])
        result['checked'] += 1
    result['unique_figures'] = len(seen)
    if not result['references']:
        issue('no_image_references')
    result['status'] = 'PASS' if not result['findings'] else 'FAIL'
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--markdown', required=True)
    parser.add_argument('--manifest', required=True)
    args = parser.parse_args(argv)
    result = validate_manifest(args.markdown, args.manifest)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
