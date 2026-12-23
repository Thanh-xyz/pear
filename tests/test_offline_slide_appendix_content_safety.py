"""Static, offline regression checks for literal appendix rendering (AP428)."""

from html.parser import HTMLParser

import pytest

from scripts.render_offline_slide_appendix import (
    CHECKLIST, DEMO, QUESTIONS, parse_appendix, render_appendix,
)


PAYLOADS = [
    '<script src="https://payload.invalid/run.js">alert("AP428")</script>',
    '<img src="https://payload.invalid/pixel" onerror="alert(428)">',
    '<iframe src="https://payload.invalid/frame" srcdoc="<script>alert(1)</script>"></iframe>',
    '<svg onload="alert(428)"><a xlink:href="javascript:alert(1)">x</a></svg>',
    '<object data="https://payload.invalid/o"></object><embed src="https://payload.invalid/e">',
    '<link rel="stylesheet" href="https://payload.invalid/style.css">',
    '<meta http-equiv="refresh" content="0;url=https://payload.invalid/redirect">',
    '<style>@import "https://payload.invalid/a.css";body{background:url(https://payload.invalid/b)}</style>',
    '<form action="https://payload.invalid/post"><input autofocus onfocus="alert(1)"></form>',
    '![remote image](https://payload.invalid/image.png) [remote link](https://payload.invalid/page)',
    '[active link](javascript:alert(428)) [data link](data:text/html,<script>alert(1)</script>)',
    '</pre></section></main><script>alert(428)</script><pre data-escape="yes">',
    '</h3><img src=//payload.invalid/x onerror=alert(428)><h3>',
    '&lt;script&gt;alert(428)&lt;/script&gt; &#60;img src=x&#62; & " \' < > √τ ≥ tiếng Việt',
    '`curl https://payload.invalid/command` $(touch AP428_MUST_NOT_EXIST) {{ execute() }}',
]


class StaticDocument(HTMLParser):
    """Keep full attribute lists, including duplicates, and decoded text nodes."""

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.ends = []
        self.comments = []
        self.blocks = {tag: [] for tag in ('pre', 'h1', 'h2', 'h3', 'a')}
        self.current = None
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, attrs))
        if tag in self.blocks:
            assert self.current is None, 'Unexpected nested literal-content element'
            self.current = (tag, [])

    def handle_endtag(self, tag):
        self.ends.append(tag)
        if self.current is not None and tag == self.current[0]:
            self.blocks[tag].append(''.join(self.current[1]))
            self.current = None

    def handle_data(self, data):
        if self.current is not None:
            self.current[1].append(data)

    def handle_comment(self, data):
        self.comments.append(data)


def synthetic_outline(payload='', location='demo', fenced=''):
    """Return source and independently constructed expected appendix sections."""
    slides = '\n'.join(
        f'### Slide {n} — synthetic {n}\n**Nội dung trên slide**\nSLIDE_ONLY_{n}\n'
        '**Trực quan/Biểu đồ**\nVISUAL_ONLY\n'
        '**Ghi chú người nói (Speaker Notes)**\nNOTES_ONLY'
        for n in range(1, 17)
    )
    sections = [(2, DEMO, 'DEMO_BEGIN\nDEMO_END'),
                (3, CHECKLIST, 'CHECKLIST_BEGIN\nCHECKLIST_END'),
                (2, QUESTIONS, '')]
    sections.extend((3, f'{n}. Câu hỏi synthetic {n}?', f'ANSWER_{n}_BEGIN\nANSWER_{n}_END')
                    for n in range(1, 11))
    index = {'demo': 0, 'checklist': 1, 'question-title': 7, 'question-body': 12}[location]
    level, title, body = sections[index]
    if payload:
        if location == 'question-title':
            title += ' ' + payload
        else:
            body += '\n' + payload
    if fenced:
        body += '\n' + fenced
    sections[index] = (level, title, body)
    appendix = '\n'.join('#' * level + ' ' + title + '\n' + body
                         for level, title, body in sections)
    return slides + '\n' + appendix, sections


def assert_literal_document(source, expected):
    html = render_appendix(source)
    doc = StaticDocument(html)
    baseline = StaticDocument(render_appendix(synthetic_outline()[0]))
    # Exact template topology/attributes: payload cannot introduce any element,
    # event, URL, style, refresh, namespace, comment or attribute (even duplicates).
    assert doc.elements == baseline.elements
    assert doc.ends == baseline.ends
    assert doc.comments == baseline.comments == []
    assert doc.current is None
    assert len(doc.blocks['pre']) == 13
    assert doc.blocks['pre'] == [body for _, _, body in expected]
    assert doc.blocks['h2'] == [title for level, title, _ in expected if level == 2]
    assert doc.blocks['h3'] == [title for level, title, _ in expected if level == 3]
    assert doc.blocks['a'] == [title for _, title, _ in expected] + ['Mục lục'] * 13
    assert parse_appendix(source) == expected
    ids = {value for _, attrs in doc.elements for key, value in attrs if key == 'id'}
    for tag, attrs in doc.elements:
        assert tag in {'html', 'head', 'meta', 'title', 'style', 'body', 'header',
                       'h1', 'h2', 'h3', 'p', 'nav', 'ul', 'li', 'a', 'main', 'section', 'pre'}
        for key, value in attrs:
            assert not key.startswith('on')
            assert key not in {'src', 'srcset', 'srcdoc', 'action', 'data', 'style'}
            if key == 'href':
                assert value.startswith('#') and value[1:] in ids
            if key == 'http-equiv':
                assert value == 'Content-Security-Policy'
    assert 'SLIDE_ONLY_' not in html and 'NOTES_ONLY' not in html
    return doc


@pytest.mark.parametrize('payload', PAYLOADS, ids=[f'payload-{n:02d}' for n in range(len(PAYLOADS))])
@pytest.mark.parametrize('location', ['demo', 'checklist', 'question-title', 'question-body'])
def test_active_content_remains_exact_literal_text(payload, location):
    source, expected = synthetic_outline(payload, location)
    assert_literal_document(source, expected)


@pytest.mark.parametrize('opening,closing', [
    ('```markdown', '```'), ('~~~~html', '~~~~'), ('   ````text', '   `````'),
])
@pytest.mark.parametrize('location', ['demo', 'question-body'])
def test_fenced_fake_boundaries_preserve_every_section_once(opening, closing, location):
    fake_structure = '\n'.join([
        opening, 'FENCE_BEGIN', f'## {DEMO}', f'### {CHECKLIST}', f'## {QUESTIONS}',
        '### 1. Fake question', '### Slide 17 — fake slide',
        '**Nội dung trên slide**', '**Trực quan/Biểu đồ**',
        '**Ghi chú người nói (Speaker Notes)**',
        '</pre><script src="https://payload.invalid/fenced.js"></script>',
        'FENCE_END', closing,
    ])
    source, expected = synthetic_outline(location=location, fenced=fake_structure)
    doc = assert_literal_document(source, expected)
    assert sum(body.count('FENCE_BEGIN') for body in doc.blocks['pre']) == 1
    assert sum(body.count('FENCE_END') for body in doc.blocks['pre']) == 1
