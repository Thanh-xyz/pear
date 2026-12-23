"""Table fidelity fixtures: literal math/code, atomic fallback, no resources."""

from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path

import pytest

from scripts.render_offline_slides import _table_cells, render_blocks, render_outline


class TableDocument(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.cells = []
        self.text = []
        self.active = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag in ('th', 'td'):
            self.active = []

    def handle_endtag(self, tag):
        if tag in ('th', 'td'):
            self.cells.append(''.join(self.active))
            self.active = None

    def handle_data(self, data):
        self.text.append(data)
        if self.active is not None:
            self.active.append(data)


def assert_safe(doc):
    assert not any(tag in ('script', 'img', 'iframe', 'link', 'object', 'embed', 'base')
                   for tag, _ in doc.tags)
    for _, attrs in doc.tags:
        assert not any(key.startswith('on') or key in ('src', 'srcset') for key in attrs)
        assert 'href' not in attrs or attrs['href'].startswith('#')


def test_math_code_and_hostile_text_roundtrip():
    header = [r'$P(A\|B)$', '`a|b`', '``a`|b``']
    data = [r'$x\|y < z$ & √2', '`x|y`',
            '<script>x</script><img src="https://invalid.example/a" onerror="x">']
    source = ('| ' + ' | '.join(header) + ' |\n| --- | :---: | ---: |\n| '
              + ' | '.join(data) + ' |')
    doc = TableDocument(render_blocks(source))
    assert doc.cells == header + data
    assert sum(tag == 'th' for tag, _ in doc.tags) == 3
    assert sum(tag == 'td' for tag, _ in doc.tags) == 3
    assert_safe(doc)


@pytest.mark.parametrize('count', range(7))
def test_consecutive_backslash_parity(count):
    prefix = 'x' + '\\' * count
    line = '| ' + prefix + '|y | z |'
    expected = [prefix + '|y', 'z'] if count % 2 else [prefix, 'y', 'z']
    assert _table_cells(line) == expected
    source = line + '\n|' + '|'.join(['---'] * len(expected)) + '|\n' + line
    assert TableDocument(render_blocks(source)).cells == expected * 2


@pytest.mark.parametrize('cell', ['`a|b`', '``a`|b``', '```a``|b```', r'`a\|b`'])
def test_exact_code_delimiters(cell):
    assert _table_cells('| ' + cell + ' | end |') == [cell, 'end']


@pytest.mark.parametrize('bad', [
    '| missing |', '| extra | cell | value |', '| a | `unclosed |',
    '| a | b \\|',
])
def test_malformed_block_is_atomic_literal(bad):
    source = '| H1 | H2 |\n| --- | --- |\n| good | row |\n' + bad + '\n| last | row |'
    doc = TableDocument(render_blocks(source))
    assert not any(tag == 'table' for tag, _ in doc.tags)
    assert ''.join(doc.text) == source
    assert_safe(doc)


def test_separator_mismatch_and_literal_html():
    source = '| <b>header</b> | two |\n| --- |\n| <script>x</script> | & |'
    doc = TableDocument(render_blocks(source))
    assert ''.join(doc.text) == source
    assert doc.cells == []
    assert_safe(doc)


def test_fenced_table_and_separate_valid_table():
    table = '| a | b |\n| --- | --- |\n| `x|y` | z |'
    source = '```\n' + table + '\n```\n\n' + table
    doc = TableDocument(render_blocks(source))
    assert sum(tag == 'table' for tag, _ in doc.tags) == 1
    assert table in ''.join(doc.text)


def test_current_outline_readonly_structure_and_placeholders():
    source = Path(__file__).resolve().parents[1] / 'report/slides_outline.md'
    before = sha256(source.read_bytes()).hexdigest()
    doc = TableDocument(render_outline(source.read_text(encoding='utf-8')))
    sections = [attrs['id'] for tag, attrs in doc.tags if tag == 'section']
    assert sections == [f'slide-{i}' for i in range(1, 17)]
    assert sum(attrs.get('class') == 'speaker-notes' for _, attrs in doc.tags) == 16
    assert sum(tag == 'nav' for tag, _ in doc.tags) == 17
    for marker in ('[PENDING_VAL_RESULT]', '[PENDING_TEST_RESULT]', 'train419', 'train438'):
        assert marker in ''.join(doc.text)
    assert_safe(doc)
    assert sha256(source.read_bytes()).hexdigest() == before
