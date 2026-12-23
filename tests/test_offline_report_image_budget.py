"""Synthetic assets only: aggregate budget measures emitted base64 bytes."""
import base64
from html import escape
from html.parser import HTMLParser
import inspect

import pytest

from scripts import render_offline_report as r


PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ahtkAAAAASUVORK5CYII=')
SIZE = len(base64.b64encode(PNG))


class Images(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.sources = []
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        if tag == 'img':
            self.sources.append(dict(attrs)['src'])


def render(root, text, budget):
    return r.render_report(text, source_dir=root, asset_root=root,
                           max_total_image_bytes=budget)


def warnings(document):
    return document.count('<span class="asset-warning">')


def test_many_valid_files_and_escaped_omission(tmp_path):
    for name in ('a.png', 'b.png', '<c&>.png'):
        (tmp_path / name).write_bytes(PNG)
    text = '![a](a.png)\n![b](b.png)\n![<alt&>](<c&>.png)'
    document = render(tmp_path, text, 2 * SIZE)
    sources = Images(document).sources
    assert len(sources) == 2
    assert sum(len(s.split(',', 1)[1].encode('ascii')) for s in sources) == 2 * SIZE
    assert warnings(document) == 1
    assert escape('![<alt&>](<c&>.png)') in document
    assert 'ngân sách tổng' in document
    assert '<alt&>' not in document
    assert document == render(tmp_path, text, 2 * SIZE)
    assert all((tmp_path / name).read_bytes() == PNG for name in ('a.png', 'b.png', '<c&>.png'))


@pytest.mark.parametrize('budget,count', [(2 * SIZE, 2), (2 * SIZE - 1, 1),
                                         (SIZE, 1), (SIZE - 1, 0), (0, 0)])
def test_exact_boundary_and_repeated_payloads(tmp_path, budget, count):
    (tmp_path / 'a.png').write_bytes(PNG)
    document = render(tmp_path, '![one](a.png) ![repeat](a.png)', budget)
    assert len(Images(document).sources) == count
    assert warnings(document) == 2 - count


@pytest.mark.parametrize('budget', [-1, True, False, 1.0, '100', None, float('inf')])
def test_invalid_budget_rejected_before_any_asset_read(tmp_path, monkeypatch, budget):
    monkeypatch.setattr(r, '_image', lambda *a: pytest.fail('invalid config read asset'))
    with pytest.raises(ValueError, match='max_total_image_bytes'):
        render(tmp_path, '![a](a.png)', budget)


def test_budget_independent_and_default_finite(tmp_path):
    (tmp_path / 'a.png').write_bytes(PNG)
    text = '![a](a.png)'
    assert type(r.MAX_TOTAL_IMAGE_BYTES) is int and 0 < r.MAX_TOTAL_IMAGE_BYTES < 100 * 1024 * 1024
    assert len(Images(render(tmp_path, text, SIZE)).sources) == 1
    assert not Images(render(tmp_path, text, 0)).sources
    assert len(Images(render(tmp_path, text, SIZE)).sources) == 1
    assert len(Images(r.render_report(text, source_dir=tmp_path, asset_root=tmp_path)).sources) == 1
    assert inspect.signature(r.render_report).parameters['max_total_image_bytes'].default == r.MAX_TOTAL_IMAGE_BYTES


def test_all_inline_contexts_share_budget_but_code_and_headings_do_not(tmp_path):
    (tmp_path / 'a.png').write_bytes(PNG)
    text = ('# ![heading](a.png)\n`![inline code](a.png)`\n'
            '```\n![fenced](a.png)\n```\n![body](a.png)\n'
            '| ![header](a.png) |\n| --- |\n| ![cell](a.png) |')
    document = render(tmp_path, text, 2 * SIZE)
    assert len(Images(document).sources) == 2
    assert warnings(document) == 1
    assert '![cell](a.png)' in document


def test_unsafe_and_oversize_do_not_spend_budget(tmp_path, monkeypatch):
    root = tmp_path / 'root'
    root.mkdir()
    (tmp_path / 'outside.png').write_bytes(PNG)
    (root / 'link.png').symlink_to(tmp_path / 'outside.png')
    (root / 'bad.svg').write_text('<svg/>')
    (root / 'big.png').write_bytes(PNG + b'x')
    (root / 'good.png').write_bytes(PNG)
    monkeypatch.setattr(r, 'MAX_IMAGE_BYTES', len(PNG))
    targets = ['../outside.png', '%2e%2e/outside.png', 'link.png',
               'https://bad.invalid/x.png', '//bad.invalid/x.png', 'bad.svg',
               'missing.png', 'big.png', 'good.png']
    document = render(root, '\n'.join(f'![x]({t})' for t in targets), SIZE)
    assert len(Images(document).sources) == 1
    assert warnings(document) == len(targets) - 1
    assert base64.b64decode(Images(document).sources[0].split(',', 1)[1]) == PNG


def test_rejected_large_payload_allows_later_smaller_image(tmp_path):
    (tmp_path / 'large.png').write_bytes(PNG + b'longer')
    (tmp_path / 'small.png').write_bytes(PNG)
    document = render(tmp_path, '![large](large.png) ![small](small.png)', SIZE)
    assert len(Images(document).sources) == 1
    assert warnings(document) == 1


@pytest.mark.parametrize('value', ['-1', 'True', '1.5'])
def test_cli_invalid_configuration_never_creates_output(tmp_path, value):
    source, output = tmp_path / 'input.md', tmp_path / 'output.html'
    source.write_text('synthetic')
    with pytest.raises(SystemExit) as exc:
        r.main(['--input', str(source), '--output', str(output), '--asset-root', str(tmp_path),
                '--max-total-image-bytes', value])
    assert exc.value.code == 2
    assert not output.exists()


def test_cli_configurable_budget(tmp_path):
    source, output = tmp_path / 'input.md', tmp_path / 'output.html'
    source.write_text('![one](a.png) ![two](a.png)')
    (tmp_path / 'a.png').write_bytes(PNG)
    assert r.main(['--input', str(source), '--output', str(output), '--asset-root', str(tmp_path),
                   '--max-total-image-bytes', str(SIZE)]) == 0
    assert len(Images(output.read_text()).sources) == 1
    assert warnings(output.read_text()) == 1
