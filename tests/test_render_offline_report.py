import base64
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path

import pytest

from scripts.render_offline_report import main, render_report


class Inspect(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.tags, self.text = [], []
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


def render(text, root):
    return render_report(text, source_dir=root, asset_root=root)


def test_headings_tables_code_escaping_and_preservation(tmp_path):
    text = '''# Tiếng Việt & <x>
## Trùng
## Trùng
| Chỉ số | Giá trị |
| --- | --- |
| diagnostic synthetic | 2.995 / 0,25% [PENDING_VAL_RESULT] |
| [Nguon2026] | [PENDING_TEST_RESULT] & <script>alert(1)</script> |
```html
# Không phải heading
![code](missing.png)
<img src="https://bad.invalid/x" onerror="alert(1)">
```
[Nguon2026]: https://example.invalid/paper
'''
    document = render(text, tmp_path)
    parsed = Inspect(document)
    visible = ''.join(parsed.text)
    for token in ('Tiếng Việt & <x>', '2.995 / 0,25%', '[PENDING_VAL_RESULT]',
                  '[PENDING_TEST_RESULT]', 'diagnostic synthetic', '[Nguon2026]',
                  '<script>alert(1)</script>', '![code](missing.png)'):
        assert token in visible
    assert [tag for tag, _ in parsed.tags].count('table') == 1
    assert not any(tag in ('script', 'img', 'iframe', 'link') for tag, _ in parsed.tags)
    ids = {attrs['id'] for _, attrs in parsed.tags if 'id' in attrs}
    hrefs = [attrs['href'] for _, attrs in parsed.tags if 'href' in attrs]
    assert len(ids) == 3
    assert all(href.startswith('#') and href[1:] in ids for href in hrefs)
    assert '@media print' in document and 'Content-Security-Policy' in document
    assert document == render(text, tmp_path)


@pytest.mark.parametrize('target', ['missing.png', '../outside.png', '%2e%2e/outside.png',
                                    'https://bad.invalid/a.png', '//bad.invalid/a.png',
                                    'file:///etc/passwd', 'data:image/png;base64,AAAA',
                                    'bad.svg', 'link.png'])
def test_rejected_assets_never_loaded(tmp_path, target):
    root = tmp_path / 'assets'
    root.mkdir()
    outside = tmp_path / 'outside.png'
    outside.write_bytes(b'\x89PNG\r\n\x1a\nnot-a-real-image')
    (root / 'link.png').symlink_to(outside)
    (root / 'bad.svg').write_text('<svg onload="alert(1)"/>')
    document = render(f'![ảnh]({target})', root)
    assert not any(tag == 'img' for tag, _ in Inspect(document).tags)
    assert 'asset-warning' in document
    assert target in ''.join(Inspect(document).text)


def test_local_png_embedded_offline(tmp_path):
    png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ahtkAAAAASUVORK5CYII=')
    (tmp_path / 'ảnh.png').write_bytes(png)
    document = render('![Chú thích & đơn vị](ảnh.png)', tmp_path)
    images = [attrs for tag, attrs in Inspect(document).tags if tag == 'img']
    assert len(images) == 1
    assert images[0]['alt'] == 'Chú thích & đơn vị'
    assert base64.b64decode(images[0]['src'].split(',', 1)[1]) == png
    assert not any('http' in value for _, attrs in Inspect(document).tags for key, value in attrs.items()
                   if key in ('src', 'href'))


def test_cli_real_draft_readonly(tmp_path):
    draft = Path('report/draft.md')
    before = draft.read_bytes()
    output = tmp_path / 'report.html'
    assert main(['--input', str(draft), '--output', str(output), '--asset-root', 'report']) == 0
    assert sha256(draft.read_bytes()).digest() == sha256(before).digest()
    parsed = Inspect(output.read_text())
    # TOC legitimately repeats heading text; compare the report body only.
    body = output.read_text().split('<main>', 1)[1].split('</main>', 1)[0]
    main_text = ''.join(Inspect(body).text)
    for token in ('[PENDING_VAL_RESULT]', '[PENDING_TEST_RESULT]', 'train438', '2.995'):
        assert main_text.count(token) == before.decode().count(token)
    assert len([1 for tag, _ in parsed.tags if tag == 'table']) > 5
    assert 'Chưa phải báo cáo nghiệm thu' in ''.join(parsed.text)


def test_cli_refuses_overwrite_and_wrong_suffix(tmp_path):
    source = tmp_path / 'draft.md'
    source.write_text('# Bản nháp')
    existing = tmp_path / 'existing.html'
    existing.write_text('do not change')
    for destination in (source, existing, tmp_path / 'result.md'):
        with pytest.raises(SystemExit) as exc:
            main(['--input', str(source), '--output', str(destination), '--asset-root', str(tmp_path)])
        assert exc.value.code == 2
    assert source.read_text() == '# Bản nháp'
    assert existing.read_text() == 'do not change'


def test_tilde_fence_and_inline_code_do_not_embed(tmp_path):
    (tmp_path / 'x.png').write_bytes(b'\x89PNG\r\n\x1a\n')
    document = render('~~~\n# Not heading\n![x](x.png)\n~~~\n`![x](x.png)`', tmp_path)
    assert not any(tag == 'img' or 'id' in attrs for tag, attrs in Inspect(document).tags)
