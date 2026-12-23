"""Offline rendering contract; no browser, network, models or PDF export."""

from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path

import pytest

from scripts.render_offline_slides import main, parse_outline, render_outline


ROOT = Path(__file__).resolve().parents[1]


class Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.text = []
        self.stack = []
        self.content_text = []
        self.notes_text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if tag not in ('meta',):
            self.stack.append((tag, attrs))

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_data(self, data):
        self.text.append(data)
        if any(attrs.get('class') == 'slide-content' for _, attrs in self.stack):
            self.content_text.append(data)
        if any(attrs.get('class') == 'speaker-notes' for _, attrs in self.stack):
            self.notes_text.append(data)


@pytest.fixture
def outline():
    slides = []
    for number in range(1, 17):
        slides.append(f'''### Slide {number} — Tiếng Việt √(2x + 3) ≥ τ · 00:30

**Nội dung trên slide**
- train419: 224/419; train438; chưa đo; unknown
- [PENDING_VAL_RESULT] [PENDING_TEST_RESULT]
- <script>alert("x")</script> & <img src="https://bad.invalid/a">

**Trực quan/Biểu đồ**
| Đại lượng | Giá trị |
|---|---:|
| x < y | √2 & τ |
![ảnh](https://bad.invalid/image.png)
[link](javascript:alert(1))

```mermaid
### Slide 99 — example, not a slide
A --> B
```

**Ghi chú người nói (Speaker Notes)**
NOTES_ONLY_{number} <b>không phải metric</b>
''')
    return '# Đề cương\n\nCảnh báo chưa đo.\n\n' + '\n'.join(slides) + '\n## Phương án dự phòng Demo\nAPPENDIX_ONLY\n'


def inspect(html):
    document = Document()
    document.feed(html)
    return document


def assert_structure(document):
    sections = [attrs for tag, attrs in document.tags if tag == 'section']
    assert [attrs['id'] for attrs in sections] == [f'slide-{i}' for i in range(1, 17)]
    assert sum(attrs.get('class') == 'speaker-notes' for _, attrs in document.tags) == 16
    assert sum(attrs.get('class') == 'slide-content' for _, attrs in document.tags) == 16
    assert sum(tag == 'style' for tag, _ in document.tags) == 1
    assert not any(tag in ('script', 'link', 'img', 'iframe', 'object', 'embed', 'base')
                   for tag, _ in document.tags)
    ids = {attrs['id'] for _, attrs in document.tags if 'id' in attrs}
    for _, attrs in document.tags:
        assert not any(key.startswith('on') or key in ('src', 'srcset') for key in attrs)
        if 'href' in attrs:
            assert attrs['href'].startswith('#')
            assert attrs['href'][1:] in ids


def test_fixture_roundtrip_escape_notes_and_tables(tmp_path, outline):
    source = tmp_path / 'outline.md'
    target = tmp_path / 'nested' / 'slides.html'
    source.write_text(outline, encoding='utf-8')
    before = source.read_bytes()
    main(['--outline', str(source), '--output', str(target)])
    html = target.read_text(encoding='utf-8')
    doc = inspect(html)
    assert_structure(doc)
    text = ''.join(doc.text)
    assert '√(2x + 3) ≥ τ' in text
    assert '<script>alert("x")</script> & <img' in text
    assert 'x < y' in text and '√2 & τ' in text
    assert sum(tag == 'table' for tag, _ in doc.tags) == 16
    assert 'APPENDIX_ONLY' not in text
    for number in range(1, 17):
        assert f'NOTES_ONLY_{number} ' in ''.join(doc.notes_text)
        assert f'NOTES_ONLY_{number} ' not in ''.join(doc.content_text)
    for marker in ('[PENDING_VAL_RESULT]', '[PENDING_TEST_RESULT]', 'train419',
                   '224/419', 'train438', 'chưa đo', 'unknown'):
        assert marker in ''.join(doc.content_text)
    assert source.read_bytes() == before
    assert '@media print' in html
    assert 'url(' not in html and '@import' not in html


def test_current_outline_readonly(tmp_path):
    source = ROOT / 'report/slides_outline.md'
    before = sha256(source.read_bytes()).hexdigest()
    target = tmp_path / 'current.html'
    main(['--outline', str(source), '--output', str(target)])
    doc = inspect(target.read_text(encoding='utf-8'))
    assert_structure(doc)
    context, slides = parse_outline(source.read_text(encoding='utf-8'))
    assert 'chưa đo' in context
    assert all(slide.content in source.read_text(encoding='utf-8') for slide in slides)
    for marker in ('[PENDING_VAL_RESULT]', '[PENDING_TEST_RESULT]', 'train419', 'train438'):
        assert marker in ''.join(doc.text)
    assert sha256(source.read_bytes()).hexdigest() == before


@pytest.mark.parametrize('change', [
    lambda text: text.replace('### Slide 16 —', '### Slide 15 —'),
    lambda text: text.replace('### Slide 1 —', '### Slide 17 —'),
    lambda text: text.replace('**Ghi chú người nói (Speaker Notes)**', '**Notes**', 1),
    lambda text: text + '\n```unclosed',
    lambda text: text.replace('**Nội dung trên slide**', 'UNCLASSIFIED\n**Nội dung trên slide**', 1),
])
def test_invalid_outline_does_not_write(tmp_path, outline, change):
    source, target = tmp_path / 'bad.md', tmp_path / 'slides.html'
    source.write_text(change(outline), encoding='utf-8')
    target.write_text('existing output', encoding='utf-8')
    with pytest.raises(SystemExit) as error:
        main(['--outline', str(source), '--output', str(target)])
    assert error.value.code == 2
    assert target.read_text(encoding='utf-8') == 'existing output'


def test_reject_overwriting_outline(tmp_path, outline):
    source = tmp_path / 'outline.md'
    source.write_text(outline, encoding='utf-8')
    with pytest.raises(SystemExit):
        main(['--outline', str(source), '--output', str(source)])
    assert source.read_text(encoding='utf-8') == outline


def test_deterministic(outline):
    assert render_outline(outline) == render_outline(outline)
