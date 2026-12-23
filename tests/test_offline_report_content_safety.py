"""Untrusted prompt/trace content stays literal in the offline HTML preview."""
import base64
import http.client
import socket
import urllib.request
from html import escape
from html.parser import HTMLParser

import pytest

from scripts import render_offline_report as renderer


PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ahtkAAAAASUVORK5CYII=')
PAYLOADS = (
    '<script>alert("prompt")</script>',
    '<img src="missing" onerror="alert(1)">',
    '<iframe src="https://model.invalid/frame"></iframe>',
    '<object data="https://model.invalid/object"></object>',
    '<embed src="https://model.invalid/embed">',
    '<a href="javascript:alert(1)">mở</a>',
    '<img src="https://model.invalid/pixel.png">',
    '<img src="//model.invalid/pixel.png">',
    '\" onerror="alert(1)" data-prompt="',
    'Tiếng Việt: giữ nguyên dấu & bất đẳng thức \\(x < y\\), $E=mc^2$',
)
CONTEXTS = ('heading', 'prose', 'table-header', 'table-cell', 'fenced-code', 'alt')


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    """Fail before DNS, socket connections or stdlib HTTP entry points."""
    def blocked(*args, **kwargs):
        pytest.fail('network access attempted in offline content safety test')

    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, blocked)
    for name in ('create_connection', 'getaddrinfo'):
        monkeypatch.setattr(socket, name, blocked)
    monkeypatch.setattr(urllib.request, 'urlopen', blocked)
    monkeypatch.setattr(http.client.HTTPConnection, 'connect', blocked)
    monkeypatch.setattr(http.client.HTTPSConnection, 'connect', blocked)


class SafetyTree(HTMLParser):
    """Inspect parsed tags/attributes, not substrings of escaped source."""
    def __init__(self, document):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.main_text = []
        self.in_main = False
        self.feed(document)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, attrs))
        if tag == 'main':
            self.in_main = True

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == 'main':
            self.in_main = False

    def handle_data(self, text):
        if self.in_main:
            self.main_text.append(text)

    def assert_inert(self):
        forbidden = {'script', 'iframe', 'object', 'embed', 'link', 'base',
                     'form', 'svg', 'math', 'audio', 'video', 'source'}
        ids = {value for _, attrs in self.tags for key, value in attrs if key == 'id'}
        for tag, attrs in self.tags:
            assert tag not in forbidden, (tag, attrs)
            for key, value in attrs:
                assert not key.lower().startswith('on'), (tag, key)
                assert key not in {'srcdoc', 'srcset', 'action', 'formaction'}, (tag, key)
                if tag == 'meta' and key == 'http-equiv':
                    assert value.lower() != 'refresh'
                if key in {'src', 'href'}:
                    # Only generated TOC fragments and embedded raster data are allowed.
                    if key == 'href':
                        assert tag == 'a' and value.startswith('#') and value[1:] in ids
                    else:
                        assert tag == 'img'
                        prefix, payload = value.split(',', 1)
                        assert prefix in {
                            'data:image/png;base64', 'data:image/jpeg;base64',
                            'data:image/gif;base64', 'data:image/webp;base64',
                        }
                        base64.b64decode(payload, validate=True)


def markdown_context(context, payload):
    return {
        'heading': f'# {payload}',
        'prose': f'Prompt nhận từ model: {payload}',
        'table-header': f'| {payload} | Trace |\n| --- | --- |\n| giữ | nguyên |',
        'table-cell': f'| Prompt | Trace |\n| --- | --- |\n| {payload} | giữ nguyên |',
        'fenced-code': f'```html\n{payload}\n```',
        'alt': f'![{payload}](local.png)',
    }[context]


@pytest.mark.parametrize('context', CONTEXTS)
@pytest.mark.parametrize('payload', PAYLOADS)
def test_payload_remains_text_not_active_markup(tmp_path, context, payload):
    (tmp_path / 'local.png').write_bytes(PNG)
    source = tmp_path / 'prompt.md'
    source.write_text(markdown_context(context, payload), encoding='utf-8')
    before = source.read_bytes()
    output = tmp_path / 'preview.html'
    assert renderer.main(['--input', str(source), '--output', str(output),
                          '--asset-root', str(tmp_path)]) == 0
    document = output.read_text(encoding='utf-8')
    tree = SafetyTree(document)
    tree.assert_inert()
    assert payload in ''.join(tree.main_text)
    assert escape(payload) in document
    assert source.read_bytes() == before
    assert (tmp_path / 'local.png').read_bytes() == PNG
    tags = [tag for tag, _ in tree.tags]
    assert {'heading': 'h1', 'prose': 'div', 'table-header': 'th',
            'table-cell': 'td', 'fenced-code': 'code', 'alt': 'img'}[context] in tags
    images = [dict(attrs) for tag, attrs in tree.tags if tag == 'img']
    if context == 'alt':
        assert len(images) == 1
        assert images[0]['alt'] == payload
        assert base64.b64decode(images[0]['src'].split(',', 1)[1]) == PNG
    else:
        assert not images


@pytest.mark.parametrize('target', (
    'https://model.invalid/pixel.png', '//model.invalid/pixel.png',
    'javascript:alert', 'JaVaScRiPt:alert',
    'data:text/html;base64,PHNjcmlwdD4=',
    'https://model.invalid/x%22onerror%3Dalert',
))
def test_markdown_urls_stay_literal(tmp_path, target):
    image_literal = f'![Ảnh & trace]({target})'
    link_literal = f'[mở]({target})'
    payload = f'{image_literal} {link_literal}'
    document = renderer.render_report(payload, source_dir=tmp_path, asset_root=tmp_path)
    tree = SafetyTree(document)
    tree.assert_inert()
    # A diagnostic warning may be inserted after the rejected image.
    # Both original literals must survive intact and in source order.
    visible = ''.join(tree.main_text)
    assert image_literal in visible and link_literal in visible
    assert visible.index(image_literal) < visible.index(link_literal)
    assert escape(image_literal) in document
    assert escape(link_literal) in document
    assert not any(tag == 'img' for tag, _ in tree.tags)


@pytest.mark.parametrize('unsafe', (
    '<script>bad</script>', '<iframe/>', '<object/>', '<embed/>',
    '<img src="data:image/png;base64,eA==" OnErRoR="bad">',
    '<a href="javascript:bad">bad</a>',
    '<img src="https://model.invalid/pixel">',
    '<img src="//model.invalid/pixel">',
))
def test_parser_oracle_rejects_active_negative_controls(unsafe):
    with pytest.raises((AssertionError, ValueError)):
        SafetyTree(unsafe).assert_inert()


def test_network_guard_is_installed():
    with pytest.raises(pytest.fail.Exception, match='network access attempted'):
        socket.create_connection(('model.invalid', 443))
