"""Read-only static offline-resource gate. No browser, network or JavaScript execution."""
from __future__ import annotations

import argparse
from collections import Counter
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import posixpath
import re
import stat
from urllib.parse import unquote, urlsplit


LIMITATIONS = [
    'Static HTML and a conservative CSS subset only; not a browser/offline runtime proof.',
    'No JavaScript execution, module graph, SVG internals, nested HTML or data payload inspection.',
    'CSS escapes, image-set, var-dependent URLs and malformed constructs require manual review.',
    'Locations are 1-based; HTML attribute locations identify the containing start tag.',
    'Only explicitly listed HTML is read; referenced local stylesheets are scanned recursively.',
]
CSS_TOKEN = re.compile(
    r'url\(\s*(?:"([^"\n]*)"|\x27([^\x27\n]*)\x27|([^\s()\x27"]*))\s*\)'
    r'|@import\s+(?:"([^"\n]*)"|\x27([^\x27\n]*)\x27)', re.I)


def _css_string_end(text, start):
    """Skip a CSS quoted string without interpreting its contents as tokens."""
    quote = text[start]
    index = start + 1
    while index < len(text):
        if text[index] == '\\':
            index += 2
        elif text[index] == quote:
            return index + 1, True
        elif text[index] in '\n\r\f':
            return index, False
        else:
            index += 1
    return len(text), False


def _css_comments(text):
    """Mask real comments, preserving offsets/newlines and quoted delimiters.

    This is lexical preprocessing, not a complete CSS grammar. Unterminated
    strings/comments are explicitly uncertain rather than silently discarded.
    """
    chars = list(text)
    index, uncertain = 0, False
    while index < len(text):
        if text[index] in '\"\x27':
            index, closed = _css_string_end(text, index)
            uncertain |= not closed
        elif text.startswith('/*', index):
            end = text.find('*/', index + 2)
            if end < 0:
                end, uncertain = len(text), True
            else:
                end += 2
            chars[index:end] = ['\n' if c == '\n' else ' ' for c in text[index:end]]
            index = end
        else:
            index += 1
    return ''.join(chars), uncertain


class Checker:
    def __init__(self, root):
        self.fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.findings = []
        self.css_seen = set()

    def add(self, file, line, column, dependency, kind, target='', severity='info'):
        self.findings.append(dict(file=file, line=line, column=column,
                                  dependency=dependency, kind=kind,
                                  target=target, severity=severity))

    def open_file(self, name):
        """Use descriptor-relative no-follow opens, including every parent component."""
        if name.startswith('/') or name in ('', '.', '..') or name.startswith('../'):
            raise ValueError('outside root')
        fd = os.dup(self.fd)
        try:
            parts = name.split('/')
            for index, part in enumerate(parts):
                if part in ('', '.', '..'):
                    raise ValueError('invalid component')
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                if index < len(parts) - 1:
                    flags |= os.O_DIRECTORY
                child = os.open(part, flags, dir_fd=fd)
                os.close(fd)
                fd = child
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError('not regular')
            return os.fdopen(os.dup(fd), 'r', encoding='utf-8')
        finally:
            os.close(fd)

    def resource(self, file, line, column, dependency, target, stylesheet=False):
        target = target.strip()
        kind, severity, local = 'invalid', 'error', None
        try:
            url = urlsplit(target)
            decoded = unquote(url.path)
            if not target:
                kind = 'empty_resource'
            elif target.startswith('#'):
                kind, severity = 'fragment', 'info'
            elif url.scheme.lower() == 'data':
                kind, severity = 'inline_data', 'info'
                if ',' not in target:
                    kind, severity = 'invalid_data', 'error'
            elif url.netloc or target.startswith('//') or url.scheme.lower() in ('http', 'https'):
                kind = 'remote_resource'
            elif url.scheme.lower() == 'file' or decoded.startswith('/') or '\\' in decoded:
                kind = 'outside_root'
            elif url.scheme:
                kind = 'unsupported_scheme'
            else:
                local = posixpath.normpath(posixpath.join(posixpath.dirname(file), decoded))
                if local == '..' or local.startswith('../') or '\x00' in local:
                    kind, local = 'outside_root', None
                else:
                    with self.open_file(local):
                        pass
                    kind, severity = 'local_present', 'info'
        except (OSError, ValueError):
            kind, local = 'missing_or_unsafe_local', None
        self.add(file, line, column, dependency, kind, target, severity)
        if stylesheet and local and severity == 'info' and local not in self.css_seen:
            self.css_seen.add(local)
            try:
                with self.open_file(local) as stream:
                    self.css(local, stream.read(), 1, 1)
            except (OSError, ValueError, UnicodeError):
                self.add(file, line, column, dependency, 'unreadable_css', target, 'error')
        if kind == 'inline_data' and stylesheet:
            self.add(file, line, column, dependency, 'inline_css_payload_not_scanned', '', 'warning')

    def css(self, file, text, line, column):
        clean, uncertain = _css_comments(text)
        remainder = list(clean)
        index = 0
        while index < len(clean):
            # Only strings reached through URL/import are resource targets.
            # Ordinary strings (e.g. content:"url(...)"), including comment
            # delimiter lookalikes, must never become dependency tokens.
            if clean[index] in '\"\x27':
                end, closed = _css_string_end(clean, index)
                uncertain |= not closed
                remainder[index:end] = ' ' * (end - index)
                index = end
                continue
            match = CSS_TOKEN.match(clean, index)
            if match is None:
                index += 1
                continue
            index = match.end()
            prefix = clean[:match.start()]
            row = line + prefix.count('\n')
            col = len(prefix.rsplit('\n', 1)[-1]) + (column if '\n' not in prefix else 1)
            target = next(value for value in match.groups() if value is not None)
            # An @import url(...) is also a stylesheet, not only quoted imports.
            before = clean[:match.start()]
            is_import = match[0].lower().startswith('@import') or bool(re.search(r'@import\s*$', before, re.I))
            self.resource(file, row, col, 'css_import' if is_import else 'css_url', target, is_import)
            remainder[match.start():match.end()] = ' ' * len(match[0])
            if is_import and not match[0].lower().startswith('@import'):
                import_prefix = re.search(r'@import\s*$', before, re.I)
                remainder[import_prefix.start():match.start()] = ' ' * (match.start() - import_prefix.start())
        rest = ''.join(remainder)
        if (uncertain or '\\' in clean
                or re.search(r'url\s*\(|image-set\s*\(|@import|/\*|var\s*\(', rest, re.I)):
            self.add(file, line, column, 'css', 'unsupported_css', '', 'warning')


class Document(HTMLParser):
    def __init__(self, checker, file):
        super().__init__(convert_charrefs=True)
        self.checker, self.file = checker, file
        self.in_style = False

    def handle_starttag(self, tag, attrs):
        line, col = self.getpos()
        col += 1
        # HTML keeps the first occurrence (attribute names are normalized by
        # HTMLParser). Report every duplicate rather than silently collapsing
        # potentially security-relevant conflicting attributes to the last one.
        first_attrs = {}
        for key, value in attrs:
            if key in first_attrs:
                self.checker.add(self.file, line, col, tag + '[' + key + ']',
                                 'duplicate_attribute', key, 'warning')
            else:
                first_attrs[key] = value
        attrs = first_attrs
        def resource(key, stylesheet=False):
            if key in attrs:
                self.checker.resource(self.file, line, col, tag + '[' + key + ']', attrs[key] or '', stylesheet)
        if tag == 'style':
            self.in_style = True
        if tag in ('img', 'script', 'iframe', 'source', 'audio', 'video', 'embed', 'input', 'track'):
            resource('src')
        if tag == 'video':
            resource('poster')
        if tag == 'object':
            resource('data')
        if tag in ('image', 'use'):
            resource('href')
            resource('xlink:href')
        if tag == 'link' and set((attrs.get('rel') or '').lower().split()) & {'stylesheet', 'icon', 'preload', 'modulepreload', 'prefetch', 'manifest'}:
            resource('href', 'stylesheet' in (attrs.get('rel') or '').lower().split())
        if tag in ('a', 'area') and 'href' in attrs:
            self.checker.add(self.file, line, col, tag + '[href]', 'hyperlink', attrs['href'] or '')
        for key in ('srcset', 'imagesrcset'):
            if key in attrs:
                value = attrs[key] or ''
                # Simple URL + optional w/x descriptor candidates. Data/ambiguous
                # comma syntax is deliberately review-required, never a clean pass.
                if 'data:' in value.lower() or '(' in value or ')' in value:
                    self.checker.add(self.file, line, col, key, 'unsupported_srcset', '', 'warning')
                else:
                    for candidate in value.split(','):
                        fields = candidate.split()
                        if not fields or len(fields) > 2 or (len(fields) == 2 and not re.fullmatch(r'\d+(?:\.\d+)?[wx]', fields[1])):
                            self.checker.add(self.file, line, col, key, 'unsupported_srcset', candidate, 'warning')
                        if fields:
                            self.checker.resource(self.file, line, col, key, fields[0])
        if 'style' in attrs:
            self.checker.css(self.file, attrs['style'] or '', line, col)
        if tag in ('script', 'iframe', 'object', 'embed', 'base') or 'srcdoc' in attrs or any(k.startswith('on') for k in attrs):
            self.checker.add(self.file, line, col, tag, 'dynamic_or_nested_content', '', 'warning')
        if tag == 'meta' and (attrs.get('http-equiv') or '').lower() == 'refresh':
            self.checker.add(self.file, line, col, tag, 'meta_refresh', attrs.get('content') or '', 'warning')

    handle_startendtag = handle_starttag

    def handle_endtag(self, tag):
        if tag == 'style':
            self.in_style = False

    def handle_data(self, data):
        if self.in_style:
            row, col = self.getpos()
            self.checker.css(self.file, data, row, col + 1)


def check_dependencies(bundle_root, html_files):
    """Inspect explicit root-relative HTML names; never glob or write the bundle."""
    names = list(html_files)
    if not names:
        raise ValueError('At least one explicit HTML path is required')
    checker = Checker(bundle_root)
    try:
        for name in names:
            name = str(name)
            try:
                with checker.open_file(name) as stream:
                    parser = Document(checker, name)
                    parser.feed(stream.read())
                    parser.close()
            except (OSError, ValueError, UnicodeError):
                checker.add(name, 1, 1, 'html', 'unreadable_or_unsafe_html', '', 'error')
    finally:
        os.close(checker.fd)
    counts = Counter(item['severity'] for item in checker.findings)
    verdict = 'FAIL' if counts['error'] else 'WARN' if counts['warning'] else 'PASS'
    return dict(verdict=verdict, html_files=names, findings=checker.findings,
                counts=dict(counts), limitations=LIMITATIONS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle-root', required=True, type=Path)
    parser.add_argument('--html', required=True, nargs='+', help='Explicit root-relative HTML paths')
    args = parser.parse_args(argv)
    try:
        result = check_dependencies(args.bundle_root, args.html)
    except (OSError, ValueError):
        print(json.dumps({'verdict': 'FAIL', 'error': 'Cannot safely open bundle root/input'}))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {'PASS': 0, 'FAIL': 1, 'WARN': 2}[result['verdict']]


if __name__ == '__main__':
    raise SystemExit(main())
