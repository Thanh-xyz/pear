"""Read-only citation-key reconciliation; not a source/content verifier.

Numeric markers plus optional finite offline author/year and arXiv registry.
Matching identifiers never verifies publication metadata or a paper's claims.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

DEFAULT_DOCUMENTS = ("report/draft.md", "report/slides_outline.md")
KEY = r"[1-9][0-9]*"
MARKER = re.compile(r"(?<!!)\[(" + KEY + r")\](?![(:\[])")
ENTRY = re.compile(r"^\s{0,3}(?:[-*+]\s+)?\[(" + KEY + r")\]\s+\S")
HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
BIB_TITLE = re.compile(r"(?:\d+[.)]?\s+)?(?:tài liệu tham khảo|references|bibliography)", re.I)
UNSUPPORTED = re.compile(
    r"\[@[^\]\n]*\]|\\(?:cite\w*|autocite)\*?(?:\[[^\]]*\])?\{[^}]*\}"
    r"|\[\d+(?:\s*[,;–-]\s*\d+)+\]"
    r"|\b[^\W\d_][\w-]*(?:\s+et al\.)?\s*\((?:19|20)\d{2}[a-z]?\)", re.UNICODE
)
AUTHOR_YEAR = re.compile(
    r"(?<![\w-])[^\W\d_][\w-]*(?:\s+et al\.|"
    r"(?:,\s*[^\W\d_][\w-]*)*(?:\s+(?:và|and|&)\s+[^\W\d_][\w-]*)?)"
    r"\s*\((?:19|20)\d{2}[a-z]?\)", re.UNICODE)
ARXIV = re.compile(r"\barXiv:\s*(\d{4}\.\d{4,5})(?:v[1-9]\d*)?(?!\w|\.\d)", re.I)
ARXIV_ID = re.compile(r"\d{4}\.\d{4,5}(?:v[1-9]\d*)?")


def validate_registry(registry):
    """Reject ambiguous identifiers; never choose a last writer on collisions."""
    aliases, arxiv, keys, errors = {}, {}, set(), []
    if not isinstance(registry, dict) or not isinstance(registry.get('entries'), list):
        return {}, {}, ['registry_entries_required']
    for entry in registry['entries']:
        if (not isinstance(entry, dict) or not isinstance(entry.get('key'), str)
                or not entry['key'].strip()
                or not isinstance(entry.get('aliases'), list)
                or not isinstance(entry.get('arxiv_ids'), list)
                or entry.get('metadata_status') != 'unverified'):
            errors.append('invalid_registry_entry')
            continue
        key = entry['key']
        if key in keys:
            errors.append('duplicate_registry_key')
        keys.add(key)
        for alias in entry['aliases']:
            if not isinstance(alias, str) or not AUTHOR_YEAR.fullmatch(alias):
                errors.append('invalid_author_year_alias')
            elif alias in aliases:
                errors.append('ambiguous_registry_alias')
            else:
                aliases[alias] = key
        for identifier in entry['arxiv_ids']:
            if not isinstance(identifier, str) or not ARXIV_ID.fullmatch(identifier):
                errors.append('invalid_arxiv_id')
                continue
            base = identifier.split('v')[0]
            if base in arxiv:
                errors.append('conflicting_registry_arxiv')
            else:
                arxiv[base] = key
    return ({}, {}, errors) if errors else (aliases, arxiv, [])


def check_text(text: str, path: str = "<memory>", registry=None) -> dict:
    """Conservative, line-based numeric subset; return unknown coverage explicitly."""
    findings = []
    citations, definitions = defaultdict(list), defaultdict(list)
    bib_level = None
    bib_sections = 0
    fence = None
    comment = False
    matches = []
    aliases, arxiv, registry_errors = validate_registry(registry) if registry is not None else ({}, {}, [])

    def finding(kind, reason, line, key=None):
        findings.append(dict(kind=kind, reason=reason, line=line, key=key))

    for reason in registry_errors:
        finding('error', reason, 0)

    def reconcile(line, number):
        for pattern, index, kind in ((AUTHOR_YEAR, aliases, 'author_year'), (ARXIV, arxiv, 'arxiv')):
            for match in pattern.finditer(line):
                identifier = match[0] if kind == 'author_year' else match[1]
                key = index.get(identifier)
                if key is None:
                    finding('unchecked', 'citation_not_in_registry', number, match[0])
                else:
                    matches.append(dict(path=path, line=number, citation=match[0],
                                        kind=kind, registry_key=key, metadata_status='unverified'))
                    finding('unchecked', 'registry_match_metadata_unverified', number, key)

    for number, raw in enumerate(text.splitlines(), 1):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", raw)
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
            continue
        if marker and not comment:
            fence = marker[1]
            continue
        # Mask comments, including multi-line comments; never parse hidden keys.
        line = ""
        rest = raw
        while rest:
            token = "-->" if comment else "<!--"
            before, found, after = rest.partition(token)
            if not comment:
                line += before
            if not found:
                break
            comment = not comment
            rest = after
        if raw.startswith("    ") or raw.startswith("\t"):
            if "[" in line or "\\cite" in line:
                finding("unchecked", "indented_block_not_parsed", number)
            continue
        # Actual report identifiers occur inside inline backticks. Only bare
        # arXiv identifiers are retained there for registry matching, not code.
        registry_line = re.sub(r"(`+)(.*?)\1(?!`)",
                               lambda m: m[2] if ARXIV.fullmatch(m[2]) else '', line)
        line = re.sub(r"(`+).*?\1(?!`)", "", line)
        heading = HEADING.match(line)
        if heading:
            level = len(heading[1])
            if bib_level is not None and level <= bib_level:
                bib_level = None
            if BIB_TITLE.fullmatch(heading[2]):
                bib_level = level
                bib_sections += 1
                continue
            # Ordinary headings outside the bibliography contain citable text
            # too, including headings that just ended a bibliography section.
        if bib_level is not None:
            entry = ENTRY.match(line)
            if entry:
                definitions[entry[1]].append(number)
            elif line.strip():
                finding("unchecked", "bibliography_line_not_parsed", number)
            continue
        if registry is not None:
            registry_line = re.sub(r"!?\[[^\]\n]*\]\([^\n]*?\)", '', registry_line)
            registry_line = re.sub(r"!?\[[^\]\n]*\]\[[^\]\n]*\]", '', registry_line)
            if not re.match(r"^ {0,3}\[[^\]]+\]:", registry_line):
                reconcile(registry_line, number)
        # Links and images are AP223's concern, not citation evidence.
        line = re.sub(r"!?\[[^\]\n]*\]\([^\n]*?\)", "", line)
        line = re.sub(r"!?\[[^\]\n]*\]\[[^\]\n]*\]", "", line)
        if re.match(r"^ {0,3}\[[^\]]+\]:", line):
            finding("unchecked", "markdown_reference_definition_not_bibliography", number)
            continue
        for match in UNSUPPORTED.finditer(line):
            if registry is not None and any(
                    start <= match.start() and match.end() <= end
                    for start, end in (m.span() for m in AUTHOR_YEAR.finditer(line))):
                continue
            finding("unchecked", "citation_like_syntax_not_supported", number, match[0])
        for match in MARKER.finditer(line):
            citations[match[1]].append(number)
    if fence:
        finding("unchecked", "unclosed_code_fence", len(text.splitlines()))
    if comment:
        finding("unchecked", "unclosed_comment", len(text.splitlines()))
    for key, lines in sorted(citations.items()):
        if key not in definitions:
            finding("error", "missing_key", lines[0], key)
    for key, lines in sorted(definitions.items()):
        if len(lines) > 1:
            finding("error", "duplicate_key", lines[1], key)
        if key not in citations:
            finding("unused", "unused_bibliography_key", lines[0], key)
    if not citations:
        finding("unchecked", "no_supported_citation_markers", 0)
    if not bib_sections:
        finding("unchecked", "no_supported_bibliography_section", 0)
    errors = sum(f["kind"] == "error" for f in findings)
    unchecked = sum(f["kind"] == "unchecked" for f in findings)
    return dict(path=path, sha256=hashlib.sha256(text.encode()).hexdigest(),
                status="FAIL" if errors else "UNCHECKED" if unchecked else "PASS_SUBSET",
                citation_occurrences=sum(map(len, citations.values())),
                citation_keys=dict(citations), bibliography_keys=dict(definitions),
                bibliography_sections=bib_sections, errors=errors, unchecked=unchecked,
                coverage=None, source_content_verified=False, findings=findings,
                registry_matches=matches)


def check_documents(repo_root: Path | str, documents=DEFAULT_DOCUMENTS, registry=None) -> dict:
    root = Path(repo_root).resolve()
    results = []
    for name in dict.fromkeys(map(str, documents)):
        try:
            relative = Path(name)
            target = (root / relative).resolve()
            if (relative.is_absolute() or not target.is_relative_to(root)
                    or any(p.startswith('.') or p.lower() in ('secrets', 'auth', 'credentials')
                           for p in target.relative_to(root).parts)
                    or target.suffix.lower() not in ('.md', '.markdown')):
                raise ValueError("unsafe_or_non_markdown_path")
            # Read bytes first, so recorded SHA-256 also preserves CRLF.
            data = target.read_bytes()
            result = check_text(data.decode('utf-8'), name, registry=registry)
            result['sha256'] = hashlib.sha256(data).hexdigest()
            results.append(result)
        except (OSError, UnicodeError, ValueError, RuntimeError):
            results.append(dict(path=name, status="ERROR", findings=[
                dict(kind="error", reason="source_unreadable_or_unsafe", line=0, key=None)]))
    registry_errors = validate_registry(registry)[2] if registry is not None else []
    statuses = {r['status'] for r in results}
    if registry_errors:
        statuses.add('FAIL')
    status = ('FAIL' if statuses & {'FAIL', 'ERROR'} else
              'UNCHECKED' if 'UNCHECKED' in statuses or not results else 'PASS_SUBSET')
    return dict(status=status, coverage=None, source_content_verified=False, documents=results,
                registry_errors=registry_errors)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('documents', nargs='*', default=list(DEFAULT_DOCUMENTS))
    parser.add_argument('--repo-root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--registry', type=Path, help='Offline JSON registry, relative to repo root')
    args = parser.parse_args(argv)
    registry = None
    if args.registry is not None:
        root = args.repo_root.resolve()
        target = (root / args.registry).resolve()
        try:
            if (args.registry.is_absolute() or not target.is_relative_to(root)
                    or target.suffix.lower() != '.json'
                    or any(p.startswith('.') or p.lower() in ('secrets', 'auth', 'credentials')
                           for p in target.relative_to(root).parts)):
                raise ValueError('unsafe_registry_path')
            registry = json.loads(target.read_text(encoding='utf-8'))
            if registry is None:
                raise ValueError('null_registry')
        except (OSError, ValueError, RuntimeError, UnicodeError):
            print(json.dumps(dict(status='FAIL', registry_errors=['registry_unreadable_or_unsafe'],
                                  source_content_verified=False)))
            return 1
    result = check_documents(args.repo_root, args.documents, registry=registry)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {'PASS_SUBSET': 0, 'FAIL': 1, 'UNCHECKED': 2}[result['status']]


if __name__ == '__main__':
    raise SystemExit(main())
