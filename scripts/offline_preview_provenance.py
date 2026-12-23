"""Explicit offline preview byte provenance (POSIX); not result certification."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat


def _parts(name):
    if (not isinstance(name, str) or not name or any(c in name for c in ('\\', ':', '\x00'))):
        raise ValueError('unsafe_path')
    parts = name.split('/')
    reserved = {'.secrets', 'secrets', '.ssh', '.aws', '.azure', '.gnupg',
                '.config', '.codex', '.opencode', 'auth', 'auth.json',
                'token', 'token.json', 'tokens.json', 'id_rsa', 'id_ed25519'}
    if any(p in ('', '.', '..') for p in parts):
        raise ValueError('unsafe_path')
    if any(p.lower().startswith('.env') or p.lower() in reserved
           or any(s in p.lower() for s in ('secret', 'credential', 'api_key', 'apikey'))
           or p.lower().endswith(('.pem', '.key', '.p12', '.pfx')) for p in parts):
        raise ValueError('credential_like_path')
    return parts


@contextmanager
def _directory(fd, parts):
    current = os.dup(fd)
    try:
        for part in parts:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=current)
            os.close(current)
            current = child
        yield current
    finally:
        os.close(current)


@contextmanager
def _root(root):
    # Walk every root component too: no ancestor symlink can bypass the policy.
    absolute = Path(os.path.abspath(root))
    parts = _parts(absolute.as_posix().lstrip('/')) if absolute != Path('/') else []
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        with _directory(fd, parts) as directory:
            yield directory
    finally:
        os.close(fd)


@contextmanager
def _file(root_fd, name):
    parts = _parts(name)
    with _directory(root_fd, parts[:-1]) as parent:
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=parent)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError('not_regular_file')
            with os.fdopen(fd, 'rb', closefd=False) as handle:
                yield handle
        finally:
            os.close(fd)


def _digest(fd, name):
    with _file(fd, name) as handle:
        digest = hashlib.sha256()
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
        return digest.hexdigest()


def _declarations(sources, outputs, assets):
    entries, seen = [], set()
    for role, names in (('source', sources), ('output', outputs), ('asset', assets)):
        if not isinstance(names, (list, tuple)) or (role != 'asset' and not names):
            raise ValueError('explicit_nonempty_sources_and_outputs_required')
        for name in names:
            _parts(name)
            if name in seen:
                raise ValueError('duplicate_path')
            seen.add(name)
            entries.append({'role': role, 'path': name})
    return sorted(entries, key=lambda entry: (entry['role'], entry['path']))


def build_sidecar(root, *, sources, outputs, assets=()):
    """Return a deterministic manifest; read only explicitly declared files.

    Call only after rendering, with all actual source/asset dependencies listed.
    This does not establish that the output was generated from those inputs.
    """
    entries = _declarations(sources, outputs, assets)
    with _root(root) as fd:
        for entry in entries:
            entry['sha256'] = _digest(fd, entry['path'])
    return {'version': 1, 'algorithm': 'sha256', 'files': entries}


def create_sidecar(root, sidecar, *, sources, outputs, assets=()):
    """Exclusively create a new sidecar; never overwrite any existing path."""
    parts = _parts(sidecar)
    entries = _declarations(sources, outputs, assets)
    if sidecar in {entry['path'] for entry in entries}:
        raise ValueError('sidecar_is_dependency')
    data = build_sidecar(root, sources=sources, outputs=outputs, assets=assets)
    payload = json.dumps(data, sort_keys=True, ensure_ascii=True, indent=2) + '\n'
    with _root(root) as fd, _directory(fd, parts[:-1]) as parent:
        target = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=parent)
        with os.fdopen(target, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(payload)
    return data


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_json_key')
        result[key] = value
    return result


def _validate(data, sidecar):
    if (not isinstance(data, dict) or set(data) != {'version', 'algorithm', 'files'}
            or type(data['version']) is not int or data['version'] != 1
            or data['algorithm'] != 'sha256' or not isinstance(data['files'], list)):
        raise ValueError('invalid_schema')
    groups = {'source': [], 'output': [], 'asset': []}
    for entry in data['files']:
        if (not isinstance(entry, dict) or set(entry) != {'role', 'path', 'sha256'}
                or not isinstance(entry['role'], str) or entry['role'] not in groups
                or not isinstance(entry['sha256'], str)
                or not re.fullmatch('[0-9a-f]{64}', entry['sha256'])):
            raise ValueError('invalid_entry')
        _parts(entry['path'])
        if entry['path'] == sidecar:
            raise ValueError('self_reference')
        groups[entry['role']].append(entry['path'])
    _declarations(groups['source'], groups['output'], groups['asset'])


def check_sidecar(root, sidecar):
    """Read-only check. CURRENT means byte identity, never correctness/officialness."""
    result = {'status': 'INVALID', 'checked': 0, 'entries': [],
              'certification': 'not_performed'}
    try:
        with _root(root) as fd:
            with _file(fd, sidecar) as handle:
                data = json.load(handle, object_pairs_hook=_pairs)
            # Validate the whole declaration before opening any dependency.
            _validate(data, sidecar)
            for entry in data['files']:
                outcome = {'path': entry['path'], 'role': entry['role']}
                try:
                    actual = _digest(fd, entry['path'])
                    result['checked'] += 1
                    outcome['status'] = 'match' if actual == entry['sha256'] else 'mismatch'
                except FileNotFoundError:
                    outcome['status'] = 'missing'
                except (OSError, ValueError):
                    outcome['status'] = 'unsafe_or_unreadable'
                result['entries'].append(outcome)
            result['status'] = ('CURRENT' if all(e['status'] == 'match' for e in result['entries'])
                                else 'STALE')
    except (OSError, ValueError, UnicodeError, RecursionError):
        result['status'] = 'INVALID'
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('create', 'check'):
        child = sub.add_parser(command)
        child.add_argument('--root', required=True)
        child.add_argument('--sidecar', required=True, help='Path relative to root')
        if command == 'create':
            child.add_argument('--source', action='append', required=True)
            child.add_argument('--output', action='append', required=True)
            child.add_argument('--asset', action='append', default=[])
    args = parser.parse_args(argv)
    if args.command == 'check':
        result = check_sidecar(args.root, args.sidecar)
        print(json.dumps(result, sort_keys=True))
        return {'CURRENT': 0, 'STALE': 1, 'INVALID': 2}[result['status']]
    try:
        create_sidecar(args.root, args.sidecar, sources=args.source,
                       outputs=args.output, assets=args.asset)
    except (OSError, ValueError):
        print(json.dumps({'status': 'INVALID', 'reason': 'unsafe_invalid_or_existing_path'}))
        return 2
    print(json.dumps({'status': 'CREATED'}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
