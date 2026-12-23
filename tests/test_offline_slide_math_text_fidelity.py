"""Literal math survives HTML entity decoding; no math engine or browser needed."""

from html.parser import HTMLParser
import socket

import pytest

from scripts.render_offline_slides import main, render_blocks


class MathDocument(HTMLParser):
    """Collect exact text per element, without stripping math whitespace/entities."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.elements = []
        self.active = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag in ('pre', 'th', 'td', 'h2', 'style'):
            self.active.append((tag, []))

    def handle_endtag(self, tag):
        if self.active and self.active[-1][0] == tag:
            name, text = self.active.pop()
            self.elements.append((name, ''.join(text)))

    def handle_data(self, data):
        for _, chunks in self.active:
            chunks.append(data)

    def texts(self, tag):
        return [text for name, text in self.elements if name == tag]


@pytest.fixture
def math_text():
    # Entity-looking source must remain literal too, not be decoded twice.
    return (
        r'$\frac{x_{i+1}^{2}}{\sqrt{a_b}} \leq \alpha$; '
        r'\(0 < x_i < 1 > y_{j} & z\); '
        r'\[\sum_{k=0}^{n} a_k\]'
        '\nTiếng Việt: αᵢ ≤ βⱼ ≥ γ² ≠ 0; √2 ∈ ℝ; −∞ < τ < ∞; '
        'x &lt; y &amp; z &#x2264; t'
    )


@pytest.fixture
def html_lookalike():
    # This is source text beside valid inequalities, never actual markup.
    return (
        'x_i < y_j & z > 0; <script>alert("math")</script> '
        '<img src="https://invalid.example/math.png" onerror="alert(1)"> '
        '<svg onload="alert(2)"><text>x_{i}</text></svg> '
        '<iframe src="https://invalid.example/frame"></iframe>'
    )


@pytest.mark.parametrize('fenced', [False, True], ids=['plain', 'fenced'])
def test_literal_math_roundtrip(math_text, html_lookalike, fenced):
    text = math_text + '\n' + html_lookalike
    source = '```latex\n' + text + '\n```' if fenced else text
    doc = MathDocument(render_blocks(source))
    assert doc.texts('pre') == [source]
    assert [tag for tag, _ in doc.tags] == ['pre']


def test_table_math_roundtrip(math_text, html_lookalike):
    headers = [r'$x_{i} < y^{2}$', r'$\alpha & \beta$']
    cells = [math_text.replace('\n', ' '), html_lookalike]
    source = ('| ' + ' | '.join(headers) + ' |\n| --- | --- |\n| '
              + ' | '.join(cells) + ' |')
    doc = MathDocument(render_blocks(source))
    assert doc.texts('th') == headers
    assert doc.texts('td') == cells
    assert {tag for tag, _ in doc.tags} == {
        'div', 'table', 'thead', 'tr', 'th', 'tbody', 'td',
    }


def test_full_outline_math_is_self_contained(
    tmp_path, monkeypatch, math_text, html_lookalike,
):
    def reject_network(*args, **kwargs):
        pytest.fail('Offline slide rendering attempted a network connection')

    monkeypatch.setattr(socket.socket, 'connect', reject_network)
    monkeypatch.setattr(socket, 'create_connection', reject_network)
    title = r'$x_{i}^{2} < y & \alpha > 0$ — αᵢ ≤ β²'
    body = math_text + '\n' + html_lookalike
    cell = r'$\frac{a_{i}}{b^{2}} < 1$ & α ≥ β'
    table = '| Formule | Valeur |\n| --- | --- |\n| ' + cell + ' | ' + html_lookalike + ' |'
    slides = [
        f'### Slide {i} — {title}\n\n'
        f'**Nội dung trên slide**\n{body}\n\n{table}\n\n'
        f'**Trực quan/Biểu đồ**\n{body}\n\n'
        f'**Ghi chú người nói (Speaker Notes)**\n{body}\n'
        for i in range(1, 17)
    ]
    outline = '# Kiểm văn bản toán\n\n' + body + '\n\n' + '\n'.join(slides)
    source, target = tmp_path / 'math.md', tmp_path / 'math.html'
    source.write_text(outline, encoding='utf-8')
    before = source.read_bytes()
    main(['--outline', str(source), '--output', str(target)])
    html = target.read_text(encoding='utf-8')
    doc = MathDocument(html)
    assert source.read_bytes() == before
    assert doc.texts('h2') == [f'Slide {i} — {title}' for i in range(1, 17)]
    # The blank line immediately before each table stays in the literal block.
    assert doc.texts('pre') == ['# Kiểm văn bản toán\n\n' + body] + [
        value for _ in range(16) for value in (body + '\n', body, body)
    ]
    assert doc.texts('td') == [cell, html_lookalike] * 16
    # An allowlist catches injected markup, including unknown/custom elements.
    assert {tag for tag, _ in doc.tags} == {
        'html', 'head', 'meta', 'title', 'style', 'body', 'header', 'h1', 'p',
        'nav', 'a', 'details', 'summary', 'pre', 'main', 'section', 'h2',
        'div', 'h3', 'table', 'thead', 'tr', 'th', 'tbody', 'td', 'aside',
    }
    for tag, attrs in doc.tags:
        assert not any(key.startswith('on') for key in attrs)
        assert not {'src', 'srcset', 'data', 'action', 'style'} & attrs.keys()
        if 'href' in attrs:
            assert tag == 'a' and attrs['href'].startswith('#')
    policies = [attrs['content'] for tag, attrs in doc.tags
                if tag == 'meta' and attrs.get('http-equiv') == 'Content-Security-Policy']
    assert len(policies) == 1
    assert "default-src 'none'" in policies[0]
    assert "base-uri 'none'" in policies[0]
    assert len(doc.texts('style')) == 1
    css = doc.texts('style')[0].lower()
    assert 'url(' not in css and '@import' not in css
    assert 'mathjax' not in html.lower() and 'cdn' not in html.lower()
