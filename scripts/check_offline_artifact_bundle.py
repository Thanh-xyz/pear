"""Read-only, explicit SHA-256 bundle manifest checker (Linux/POSIX)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat


def _secret(parts):
    """Conservative filename policy, not a detector of secret file contents."""
    reserved = {'.secrets', 'secrets', '.ssh', '.aws', '.azure', '.gnupg',
                '.config', '.codex', '.opencode', 'auth', 'auth.json',
                'credentials', 'credentials.json', 'token', 'token.json',
                'tokens.json', 'id_rsa', 'id_ed25519'}
    return any(p.lower().startswith('.env') or p.lower() in reserved
               or p.lower().endswith(('.pem', '.key', '.p12', '.pfx'))
               or any(word in p.lower() for word in ('secret', 'credential', 'api_key', 'apikey'))
               for p in parts)


def _parts(name):
    if not isinstance(name, str) or not name or '\x00' in name or '\\' in name:
        raise ValueError('invalid_path')
    parts = name.split('/')
    if PureWindowsPath(name).drive or any(p in ('', '.', '..') for p in parts):
        raise ValueError('unsafe_path')
    if _secret(parts):
        raise ValueError('secret_path')
    return parts


def _open_root(bundle_root):
    """Open each directory relative to its parent, without following symlinks.

    Preserve ``..`` until traversal: normalizing ``link/../bundle`` first would
    silently skip a symlink component. The returned descriptor belongs to caller.
    """
    path = Path(bundle_root)
    if not path.is_absolute():
        path = Path.cwd() / path
    if _secret(path.parts):
        raise ValueError('secret_bundle_root')
    directory = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=directory)
            os.close(directory)
            directory = child
        return directory
    except BaseException:
        os.close(directory)
        raise


def _open_regular(root_fd, parts):
    """Descriptor-relative traversal: no symlinks, including intermediate dirs."""
    directory = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            new = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                          dir_fd=directory)
            os.close(directory)
            directory = new
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise ValueError('not_regular_file')
        return os.fdopen(fd, 'rb')
    finally:
        os.close(directory)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_key')
        result[key] = value
    return result


def _extras(root_fd, declared, manifest_name):
    """List names only; never follow links or descend into secret directories."""
    found = []

    def walk(fd, prefix=''):
        with os.scandir(fd) as entries:
            for entry in sorted(entries, key=lambda item: item.name):
                name = prefix + entry.name
                if _secret(name.split('/')):
                    found.append({'path': name, 'status': 'excluded_secret_path'})
                elif entry.is_dir(follow_symlinks=False):
                    child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                    dir_fd=fd)
                    try:
                        walk(child, name + '/')
                    finally:
                        os.close(child)
                elif name not in declared and name != manifest_name:
                    found.append({'path': name, 'status': 'unverified'})

    walk(root_fd)
    return found


def validate_bundle(bundle_root, manifest):
    """Validate explicit manifest filesystem path, which must be inside root.

    Returns JSON-serializable counts and per-entry outcomes. ``checked`` counts
    files actually hashed (including mismatches); extras never count as checked.
    No schema inference, file execution, network access or content writes.
    """
    result = {'status': 'INVALID_MANIFEST',
              'counts': {'checked': 0, 'missing': 0, 'mismatch': 0, 'invalid': 0},
              'entries': [], 'unverified': [], 'errors': []}
    root_fd = None
    try:
        root = Path(os.path.abspath(bundle_root))
        manifest_path = Path(os.path.abspath(manifest))
        if _secret(root.parts):
            raise ValueError('secret_bundle_root')
        # Do not resolve the manifest: its symlinks must be rejected, not followed.
        relative = manifest_path.relative_to(root).as_posix()
        manifest_parts = _parts(relative)
        root_fd = _open_root(bundle_root)
        with _open_regular(root_fd, manifest_parts) as handle:
            mapping = json.load(handle, object_pairs_hook=_pairs)
        if not isinstance(mapping, dict):
            raise ValueError('manifest_not_object')
    except (OSError, ValueError, UnicodeError, RecursionError):
        result['counts']['invalid'] += 1
        result['errors'].append('manifest_unreadable_or_invalid')
        if root_fd is not None:
            os.close(root_fd)
        return result

    try:
        for name, digest in mapping.items():
            entry = {'path': name}
            try:
                parts = _parts(name)
                if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', digest):
                    raise ValueError('invalid_digest')
                with _open_regular(root_fd, parts) as handle:
                    hasher = hashlib.sha256()
                    for chunk in iter(lambda: handle.read(1024 * 1024), b''):
                        hasher.update(chunk)
                    actual = hasher.hexdigest()
                result['counts']['checked'] += 1
                entry['status'] = 'match' if actual == digest.lower() else 'mismatch'
                if entry['status'] == 'mismatch':
                    result['counts']['mismatch'] += 1
            except FileNotFoundError:
                entry['status'] = 'missing'
                result['counts']['missing'] += 1
            except (OSError, ValueError) as exc:
                entry['status'] = 'invalid'
                entry['reason'] = str(exc) if isinstance(exc, ValueError) else 'unsafe_or_unreadable_file'
                result['counts']['invalid'] += 1
            result['entries'].append(entry)
        try:
            result['unverified'] = _extras(root_fd, set(mapping), relative)
        except OSError:
            result['errors'].append('inventory_incomplete')
            result['counts']['invalid'] += 1
        counts = result['counts']
        result['status'] = ('INVALID_BUNDLE' if counts['invalid'] else
                            'MISSING' if counts['missing'] else
                            'MISMATCH' if counts['mismatch'] else 'OK')
        return result
    finally:
        os.close(root_fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle-root', required=True)
    parser.add_argument('--manifest', required=True, help='Explicit filesystem path, relative to cwd or absolute')
    args = parser.parse_args(argv)
    result = validate_bundle(args.bundle_root, args.manifest)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return {'OK': 0, 'INVALID_MANIFEST': 2}.get(result['status'], 1)


if __name__ == '__main__':
    raise SystemExit(main())
