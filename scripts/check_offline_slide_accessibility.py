"""Read-only, conservative HTML slide structure checks; never renders or fetches.

PASS means only that the implemented structural checks found nothing. This is
not a CSS engine, accessible-name implementation, WCAG audit or print preview.
"""

import argparse
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import unquote


@dataclass(eq=False)
class Node:
    tag: str
    attrs: dict
    line: int
    parent: object = None
    children: list = field(default_factory=list)
    text: str = ''

    def ancestors(self):
        node = self
        while node:
            yield node
            node = node.parent


class Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node('document', {}, 1)
        self.current = self.root
        self.nodes = []

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs), self.getpos()[0], self.current)
        self.current.children.append(node)
        self.nodes.append(node)
        if tag not in {'area', 'base', 'br', 'col', 'embed', 'hr', 'img',
                       'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        parent = self.current
        self.handle_starttag(tag, attrs)
        self.current = parent

    def handle_endtag(self, tag):
        for node in self.current.ancestors():
            if node.tag == tag:
                self.current = node.parent or self.root
                break

    def handle_data(self, text):
        self.current.text += text


def descendants(node):
    yield node
    for child in node.children:
        yield from descendants(child)


def visible_text(node):
    if (node.tag in {'script', 'style'} or 'hidden' in node.attrs
            or node.attrs.get('aria-hidden') == 'true'):
        return ''
    return node.text + ' '.join(visible_text(child) for child in node.children)


def is_slide(node):
    return 'slide' in node.attrs.get('class', '').split()


def simple_match(selector, node):
    """Small documented subset: tag, .class, #id, compound and descendants."""
    parts = selector.strip().split()
    if not parts or any(not re.fullmatch(r'(?:[\w-]+|\*)?(?:[.#][\w-]+)*', p)
                        for p in parts):
        return False

    def atom(part, candidate):
        tag = re.match(r'^[\w-]+|^\*', part)
        return ((not tag or tag[0] == '*' or tag[0] == candidate.tag)
                and all(value in candidate.attrs.get('class', '').split()
                        if kind == '.' else value == candidate.attrs.get('id')
                        for kind, value in re.findall(r'([.#])([\w-]+)', part)))

    if not atom(parts[-1], node):
        return False
    parent = node.parent
    for part in reversed(parts[:-1]):
        while parent and not atom(part, parent):
            parent = parent.parent
        if parent is None:
            return False
        parent = parent.parent
    return True


def css_blocks(css):
    """Walk balanced blocks, preserving offsets for findings (not full CSS)."""
    pos = 0
    while pos < len(css):
        start = css.find('{', pos)
        if start < 0:
            break
        depth, end = 1, start + 1
        while end < len(css) and depth:
            depth += (css[end] == '{') - (css[end] == '}')
            end += 1
        yield css[pos:start].strip(), css[start + 1:end - 1], pos
        pos = end


def check_html(html):
    doc = Document()
    doc.feed(html)
    findings = []
    slides = [n for n in doc.nodes if is_slide(n)]

    def add(code, node, message):
        slide = next((n for n in node.ancestors() if is_slide(n)), None)
        findings.append({'code': code, 'line': node.line,
                         'slide_id': slide.attrs.get('id') if slide else None,
                         'message': message})

    ids = {}
    for node in doc.nodes:
        ident = node.attrs.get('id')
        if ident is not None:
            if ident in ids:
                add('duplicate_id', node, f'Duplicate ID {ident!r}; first at line {ids[ident].line}')
            ids.setdefault(ident, node)
    if not slides:
        add('missing_slides', doc.root, 'Expected elements with class="slide"')
    language = next((n.attrs.get('lang', '').strip() for n in doc.nodes if n.tag == 'html'), '')
    if not language:
        add('missing_language', doc.root, 'html needs a nonempty lang attribute')

    def named(node):
        refs = node.attrs.get('aria-labelledby', '').split()
        if refs:
            return ' '.join(visible_text(ids[r]) for r in refs if r in ids).strip()
        return (node.attrs.get('aria-label', '').strip() or visible_text(node).strip()
                or ' '.join(c.attrs.get('alt', '') for c in descendants(node) if c.tag == 'img').strip())

    for slide in slides:
        if not slide.attrs.get('id', '').strip():
            add('missing_slide_id', slide, 'Slide needs a nonempty ID')
        if not any(n.tag in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'} and named(n)
                   for n in descendants(slide)):
            add('missing_heading', slide, 'Slide needs a nonempty heading')
    for node in doc.nodes:
        href = node.attrs.get('href', '')
        if href.startswith('#') and unquote(href[1:]) not in ids:
            add('broken_fragment', node, f'No target for {href!r}')
        if node.tag == 'a' and (href.startswith('#') or any(
                n.tag == 'nav' or n.attrs.get('role') == 'navigation' for n in node.ancestors())):
            if not named(node):
                add('unnamed_navigation', node, 'Navigation link has no readable name')
            if 'href' not in node.attrs or re.fullmatch(r'-\d+', node.attrs.get('tabindex', '')):
                add('keyboard_link', node, 'Navigation link missing href or removed from tab order')
        if node.tag == 'script' or any(k.startswith('on') for k in node.attrs):
            add('javascript_present', node, 'JavaScript present; no execution performed')
        if (node.tag in {'link', 'iframe', 'object', 'embed', 'base'}
                or any(k in node.attrs for k in ('src', 'srcset', 'poster'))
                or (href and not href.startswith('#') and node.tag == 'a')):
            add('resource_dependency', node, 'Resource or non-fragment link requires offline review; not loaded')

    # Assess the slide container/content and their ancestors, not intentionally
    # collapsed speaker notes. This deliberately reports potential hiding even
    # if a later CSS override might restore it (no cascade simulation).
    essential = set()
    for slide in slides:
        essential.update(slide.ancestors())
        essential.update(n for n in descendants(slide)
                         if 'speaker-notes' not in n.attrs.get('class', '').split()
                         and not any(a.tag == 'details' for a in n.ancestors()))
    hiding = re.compile(r'(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|opacity\s*:\s*0(?:\D|$)|content-visibility\s*:\s*hidden)', re.I)
    for node in essential:
        if 'hidden' in node.attrs or hiding.search(node.attrs.get('style', '')):
            add('nojs_hidden_content', node, 'Essential content may be hidden without JavaScript')

    print_break = False

    def inspect_css(css, owner, mode='default'):
        nonlocal print_break
        css = re.sub(r'/\*.*?\*/', lambda m: ' ' * len(m[0]), css, flags=re.S)
        if re.search(r'url\s*\(|@import', css, re.I):
            add('css_resource_dependency', owner, 'CSS resource reference; not loaded')
        for selector, body, _ in css_blocks(css):
            if selector.startswith('@media'):
                query = selector[6:].strip().lower()
                inspect_css(body, owner, 'print' if query == 'print' else 'conditional')
                continue
            if selector.startswith('@'):
                add('css_manual_review', owner, 'CSS at-rule outside supported subset')
                continue
            selectors = selector.split(',')
            matched = [n for n in essential if any(simple_match(s, n) for s in selectors)]
            if hiding.search(body) and matched:
                add('print_hidden_content' if mode == 'print' else 'nojs_hidden_content',
                    next((n for n in matched if is_slide(n)), matched[0]),
                    f'Potential hiding rule {selector!r}; review cascade manually')
            if mode == 'print' and any(any(simple_match(s, n) for s in selectors) for n in slides):
                print_break |= bool(re.search(r'(?:page-break-(?:before|after)\s*:\s*(?:always|page)|break-(?:before|after)\s*:\s*page)', body, re.I))
            if hiding.search(body) and not matched:
                # Unsupported selectors must not silently certify a JS-only deck.
                if any(not re.fullmatch(r'[\w.#*\s-]+', s) for s in selectors):
                    add('css_manual_review', owner, f'Cannot assess hiding selector {selector!r}')

    for node in doc.nodes:
        if node.tag == 'style':
            inspect_css(node.text, node, 'print' if node.attrs.get('media') == 'print' else 'default')
    if not print_break:
        add('missing_print_fallback', doc.root, 'Need inline @media print slide page-break structure')
    return {'verdict': 'WARN' if findings else 'PASS', 'slide_count': len(slides),
            'findings': findings, 'scope': 'structural_only',
            'manual_checks': ['keyboard interaction/focus', 'no-JS visual reading',
                              'offline print preview/pagination', 'accessibility review']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('html', type=Path)
    args = parser.parse_args(argv)
    try:
        result = check_html(args.html.read_text(encoding='utf-8'))
    except (OSError, UnicodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result['findings'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
