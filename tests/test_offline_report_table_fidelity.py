"""Report-only table regression: no slide renderer dependency or output writes."""
from html.parser import HTMLParser

import pytest

from scripts.render_offline_report import _table_cells, render_report


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.tags, self.cells, self.text = [], [], []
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


def render(source, root):
    html = render_report(source, source_dir=root, asset_root=root)
    return Document(html.split('<main>', 1)[1].split('</main>', 1)[0]), html


def safe(doc):
    assert not any(tag in ('script', 'img', 'iframe', 'link', 'object', 'embed')
                   for tag, _ in doc.tags)
    assert not any(key.startswith('on') or key in ('href', 'src', 'srcset')
                   for _, attrs in doc.tags for key in attrs)


@pytest.mark.parametrize('cell', ['`a|b`', '``a`|b``', '```a``|b```',
                                   r'`a\|b`', r'$P(A\|B) = \|x\|$',
                                   r'a\|b', r'\`literal'])
def test_code_math_and_escaped_pipe(tmp_path, cell):
    source = f'| Formula | Status |\n| :--- | ---: |\n| {cell} | PENDING_VAL_RESULT synthetic |'
    doc, html = render(source, tmp_path)
    assert doc.cells == ['Formula', 'Status', cell, 'PENDING_VAL_RESULT synthetic']
    assert [tag for tag, _ in doc.tags].count('th') == 2
    assert [tag for tag, _ in doc.tags].count('td') == 2
    assert 'Content-Security-Policy' in html and 'DRAFT' in html
    assert 'PENDING_TEST_RESULT' in html
    safe(doc)


@pytest.mark.parametrize('count', range(7))
def test_backslash_parity(tmp_path, count):
    prefix = 'x' + '\\' * count
    line = '| ' + prefix + '|y | z |'
    expected = [prefix + '|y', 'z'] if count % 2 else [prefix, 'y', 'z']
    assert _table_cells(line) == expected
    source = line + '\n|' + '|'.join(['---'] * len(expected)) + '|\n' + line
    doc, _ = render(source, tmp_path)
    assert doc.cells == expected * 2


@pytest.mark.parametrize('bad', ['| missing |', '| extra | cell | value |',
                               '| a | `unclosed |', '| a | ``wrong` |',
                               '| a | b \\|', '| --- |'])
def test_malformed_block_is_atomic_literal(tmp_path, bad, monkeypatch):
    monkeypatch.setattr('scripts.render_offline_report._image',
                        lambda *args: pytest.fail('literal fallback read an image'))
    source = ('| H1 | H2 |\n| --- | --- |\n| ![x](local.png) | good |\n'
              + bad + '\n| <script>x</script> | & last |')
    doc, _ = render(source, tmp_path)
    assert not any(tag == 'table' for tag, _ in doc.tags)
    assert ''.join(doc.text) == source
    safe(doc)


def test_hostile_cells_remain_inert(tmp_path):
    payload = '<script>x</script><img src="https://invalid.example/x" onerror="x">'
    link = '[x](javascript:alert) ![x](https://invalid.example/x.png)'
    source = f'| HTML | Links |\n| --- | --- |\n| {payload} | {link} |'
    doc, _ = render(source, tmp_path)
    assert doc.cells[:3] == ['HTML', 'Links', payload]
    assert link in doc.cells[3]
    safe(doc)


def test_fences_and_separate_valid_table(tmp_path):
    table = '| a | b |\n| --- | --- |\n| ``x`|y`` | z |'
    doc, _ = render('```\n' + table + '\n```\n\n' + table, tmp_path)
    assert [tag for tag, _ in doc.tags].count('table') == 1
    assert table in ''.join(doc.text)


def test_separator_width_mismatch_is_literal(tmp_path):
    source = '| a | b |\n| --- |\n| c | d |'
    doc, _ = render(source, tmp_path)
    assert ''.join(doc.text) == source
    assert doc.cells == []


@pytest.mark.parametrize('exists', [False, True], ids=['missing-image', 'existing-image'])
@pytest.mark.parametrize('delimiter', ['``', '```'])
@pytest.mark.parametrize('context', ['table', 'prose'])
def test_nested_backticks_protect_image_syntax(tmp_path, monkeypatch, exists, delimiter, context):
    if exists:
        (tmp_path / 'x.png').write_bytes(b'\x89PNG\r\n\x1a\n')
    monkeypatch.setattr('scripts.render_offline_report._image',
                        lambda *args: pytest.fail('code span called _image'))
    cell = delimiter + 'a`![x](x.png)`b|c' + delimiter
    source = ('| Code | Status |\n| --- | --- |\n| ' + cell + ' | ok |'
              if context == 'table' else 'Inline: ' + cell)
    doc, _ = render(source, tmp_path)
    if context == 'table':
        assert doc.cells == ['Code', 'Status', cell, 'ok']
        assert [tag for tag, _ in doc.tags].count('th') == 2
        assert [tag for tag, _ in doc.tags].count('td') == 2
    else:
        assert ''.join(doc.text) == 'Inline: ' + cell
    assert not any(attrs.get('class') == 'asset-warning' for _, attrs in doc.tags)
    safe(doc)
