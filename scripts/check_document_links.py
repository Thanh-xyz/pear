"""Offline, conservative Markdown document-link validation (no third-party parser)."""
from __future__ import annotations

import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import unquote, urlsplit

DEFAULT_DOCUMENTS = ("README.md", "report/draft.md", "report/slides_outline.md")
LINK = re.compile(r'(?<!!)\[([^\[\]\n]*)\]\(\s*(<[^<>\n]*>|[^\s()<>]*)(?:\s+"[^"\n]*")?\s*\)')
IMAGE = re.compile(r'!\[[^\]\n]*\]\([^\n]*?\)')


def visible_lines(text: str) -> list[tuple[int, str]]:
    """Keep source lines; omit backtick/tilde fences and mask inline code."""
    result = []
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', line)
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
            continue
        if marker:
            fence = marker[1]
            continue
        # Preserve code content in headings (it contributes to their slug).
        result.append((number, line))
    return result


def heading_anchors(text: str) -> set[str]:
    """Documented Unicode slug subset, with collision-aware numeric suffixes."""
    anchors = set()
    lines = visible_lines(text)
    for i, (_, line) in enumerate(lines):
        atx = re.match(r'^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$', line)
        setext = i + 1 < len(lines) and lines[i + 1][0] == lines[i][0] + 1 and re.fullmatch(r' {0,3}(?:=+|-+)\s*', lines[i + 1][1])
        if not atx and not (line.strip() and setext):
            continue
        title = atx[1] if atx else line.strip()
        title = LINK.sub(lambda m: m[1], title)
        title = html.unescape(re.sub(r'<[^>]*>', '', title)).lower()
        slug = ''.join(c for c in title if c.isspace() or c in '-_' or unicodedata.category(c)[0] in 'LNM')
        slug = re.sub(r'\s', '-', slug)
        candidate, suffix = slug, 0
        while candidate in anchors:
            suffix += 1
            candidate = f'{slug}-{suffix}'
        anchors.add(candidate)
    return anchors


def _safe_path(root: Path, base: Path, raw: str) -> Path:
    decoded = unquote(raw)
    parts = Path(decoded).parts
    if '\x00' in decoded or '\\' in decoded or Path(decoded).is_absolute():
        raise ValueError('unsafe_path')
    if any(p.startswith('.') and p not in ('.', '..') for p in parts):
        raise ValueError('private_path')
    # Resolve symlinks before any file read/stat of the destination.
    target = (base / decoded).resolve()
    if not target.is_relative_to(root):
        raise ValueError('outside_repo')
    relative = target.relative_to(root)
    if any(p.startswith('.') or p.lower() in ('secrets', 'credentials', 'auth') for p in relative.parts):
        raise ValueError('private_path')
    return target


def check_document_links(repo_root: Path | str, documents=DEFAULT_DOCUMENTS) -> dict:
    """Read only explicitly allowlisted Markdown sources; never fetch URLs.

    Returns deterministic findings and coverage counters, without modifying files.
    Anchor targets outside the read allowlist are unsupported, not silently passed.
    """
    root = Path(repo_root).resolve()
    findings, sources = [], {}
    counts = Counter(documents=0, checked=0, external_skipped=0, images_skipped=0, unsupported=0)

    def finding(path, line, target, reason, kind='error'):
        findings.append(dict(path=path, line=line, target=target, reason=reason, kind=kind))
        if kind == 'unsupported':
            counts['unsupported'] += 1

    for name in dict.fromkeys(documents):
        name = str(name)
        try:
            path = _safe_path(root, root, name)
            if path.suffix.lower() not in ('.md', '.markdown'):
                raise ValueError('source_not_markdown')
            sources[path] = (name, path.read_text(encoding='utf-8'))
            counts['documents'] += 1
        except (ValueError, OSError, UnicodeError, RuntimeError) as exc:
            finding(name, 0, name, str(exc) if isinstance(exc, ValueError) else 'source_unreadable')
    anchors = {p: heading_anchors(text) for p, (_, text) in sources.items()}
    for path, (name, text) in sources.items():
        for number, raw_line in visible_lines(text):
            line = re.sub(r'(`+).*?\1', '', raw_line)
            counts['images_skipped'] += len(IMAGE.findall(line))
            line = IMAGE.sub('', line)
            matches = list(LINK.finditer(line))
            remainder = LINK.sub('', line)
            if re.search(r'\[[^\]\n]+\]|<\s*(?:a|img)\b|<!--|^ {4}\S', remainder, re.I):
                finding(name, number, remainder.strip(), 'unsupported_markdown_syntax', 'unsupported')
            for match in matches:
                target = html.unescape(match[2].strip('<>'))
                try:
                    url = urlsplit(target)
                except ValueError:
                    finding(name, number, target, 'invalid_url')
                    continue
                if url.scheme or url.netloc:
                    counts['external_skipped'] += 1
                    continue
                counts['checked'] += 1
                try:
                    dest = _safe_path(root, path.parent, url.path) if url.path else path
                except (ValueError, OSError, RuntimeError) as exc:
                    finding(name, number, target, str(exc) if isinstance(exc, ValueError) else 'unsafe_path')
                    continue
                if not dest.is_file():
                    finding(name, number, target, 'missing_file' if not dest.exists() else 'target_not_file')
                    continue
                if url.query:
                    finding(name, number, target, 'query_not_supported', 'unsupported')
                if url.fragment:
                    if dest not in anchors:
                        finding(name, number, target, 'anchor_target_not_allowlisted_markdown', 'unsupported')
                    elif unquote(url.fragment) not in anchors[dest]:
                        finding(name, number, target, 'missing_anchor')
    errors = sum(f['kind'] == 'error' for f in findings)
    return dict(status='FAIL' if errors else 'WARN' if counts['unsupported'] else 'PASS',
                counts=dict(counts, errors=errors), findings=findings)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-root', type=Path, default=Path('.'))
    parser.add_argument('--document', action='append', help='Repeatable source/read allowlist, relative to root')
    args = parser.parse_args(argv)
    result = check_document_links(args.repo_root, args.document if args.document is not None else DEFAULT_DOCUMENTS)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {'PASS': 0, 'FAIL': 1, 'WARN': 2}[result['status']]


if __name__ == '__main__':
    raise SystemExit(main())
